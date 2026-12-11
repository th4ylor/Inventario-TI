import io
import threading
import time
import uuid
from pathlib import Path

from flask import current_app, g
from PIL import Image, ImageFilter

from .db import obter_banco, agora_utc, transacao
from .security import ErroDaAplicacao


_sessoes_modelo = {}
_trava_sessoes = threading.Lock()
_trava_inferencia = threading.Lock()
_aquecimentos_em_andamento = set()


def recorte_automatico_disponivel():
    """Informa se a biblioteca opcional de remoção de fundo está instalada."""
    try:
        from importlib.util import find_spec
        return find_spec("rembg") is not None
    except (ImportError, ValueError):
        return False


def _obter_sessao_do_modelo():
    from rembg import new_session

    diretorio_modelos = Path(current_app.config["DATA_DIR"]) / "image-models"
    diretorio_modelos.mkdir(parents=True, exist_ok=True)
    nome_modelo = current_app.config.get("PHOTO_CUTOUT_MODEL", "u2netp")
    chave_cache = (str(diretorio_modelos.resolve()), nome_modelo)
    with _trava_sessoes:
        sessao_modelo = _sessoes_modelo.get(chave_cache)
        if sessao_modelo is None:
            # A biblioteca rembg guarda os pesos ONNX em U2NET_HOME. Mantemos
            # os arquivos junto dos dados para reutilizá-los após reiniciar.
            import os
            os.environ["U2NET_HOME"] = str(diretorio_modelos)
            sessao_modelo = new_session(nome_modelo)
            _sessoes_modelo[chave_cache] = sessao_modelo
    return sessao_modelo


def aquecer_modelo_em_segundo_plano(aplicacao):
    """Carrega os pesos do rembg antes do primeiro pedido de capa."""
    if aplicacao.config.get("TESTING"):
        return

    diretorio_modelos = Path(aplicacao.config["DATA_DIR"]) / "image-models"
    nome_modelo = aplicacao.config.get("PHOTO_CUTOUT_MODEL", "u2netp")
    chave_cache = (str(diretorio_modelos.resolve()), nome_modelo)
    with _trava_sessoes:
        if chave_cache in _sessoes_modelo or chave_cache in _aquecimentos_em_andamento:
            return
        _aquecimentos_em_andamento.add(chave_cache)

    def aquecer():
        try:
            with aplicacao.app_context():
                _obter_sessao_do_modelo()
                aplicacao.logger.info("Modelo de recorte %s pronto.", nome_modelo)
        except Exception:
            aplicacao.logger.exception("Não foi possível aquecer o modelo de recorte %s.", nome_modelo)
        finally:
            with _trava_sessoes:
                _aquecimentos_em_andamento.discard(chave_cache)

    threading.Thread(target=aquecer, name="rembg-model-warmup", daemon=True).start()


def preparar_foto_de_catalogo(bytes_da_foto):
    """Remove o fundo localmente e mantém os pixels originais do equipamento."""
    if not recorte_automatico_disponivel():
        raise ErroDaAplicacao("O recorte automático não está instalado neste servidor.", 503)

    from rembg import remove

    # As capas são renderizadas em 900×900; processar originais de 2400 px
    # custa mais CPU e memória sem melhorar o tamanho final exibido.
    with Image.open(io.BytesIO(bytes_da_foto)) as imagem_original:
        imagem_reduzida = imagem_original.convert("RGB")
        imagem_reduzida.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
        buffer_reduzido = io.BytesIO()
        imagem_reduzida.save(buffer_reduzido, "JPEG", quality=92)
    bytes_da_foto = buffer_reduzido.getvalue()

    sessao_modelo = _obter_sessao_do_modelo()
    with _trava_inferencia:
        recorte = remove(bytes_da_foto, session=sessao_modelo, alpha_matting=False)

    with Image.open(io.BytesIO(recorte)) as imagem_recortada:
        imagem_rgba = imagem_recortada.convert("RGBA")
    canal_transparencia = imagem_rgba.getchannel("A")
    # Ignora pontos transparentes isolados ao calcular os limites do objeto.
    limites = canal_transparencia.point(lambda valor: 255 if valor > 12 else 0).getbbox()
    if not limites:
        raise ValueError("Nenhum objeto foi encontrado na foto.")
    esquerda, topo, direita, base = limites
    margem_x = max(2, round((direita - esquerda) * .025))
    margem_y = max(2, round((base - topo) * .025))
    limites = (
        max(0, esquerda - margem_x),
        max(0, topo - margem_y),
        min(imagem_rgba.width, direita + margem_x),
        min(imagem_rgba.height, base + margem_y),
    )

    objeto = imagem_rgba.crop(limites)
    objeto.thumbnail((758, 758), Image.Resampling.LANCZOS)
    posicao_x = (900 - objeto.width) // 2
    posicao_y = (900 - objeto.height) // 2
    tela = Image.new("RGB", (900, 900), "#f8fafc")
    sombra = Image.new("L", tela.size)
    sombra.paste(objeto.getchannel("A").point(lambda valor: valor // 5), (posicao_x + 5, posicao_y + 12))
    tela.paste("#25344a", (0, 0, 900, 900), sombra.filter(ImageFilter.GaussianBlur(12)))
    tela.paste(objeto, (posicao_x, posicao_y), objeto)
    buffer_saida = io.BytesIO()
    tela.save(buffer_saida, "PNG")
    return buffer_saida.getvalue()


def gerar_capa_fotografica(photo_id, capa_anterior=None):
    source = obter_banco().execute("SELECT filename FROM photos WHERE id=?", (photo_id,)).fetchone()
    if not source:
        raise ErroDaAplicacao("Foto não encontrada.", 404)
    if not recorte_automatico_disponivel():
        raise ErroDaAplicacao("O recorte automático não está instalado neste servidor.", 503)

    stamp, token = int(time.time()), uuid.uuid4().hex
    with transacao():
        row = obter_banco().execute("SELECT * FROM illustrations WHERE photo_id=?", (photo_id,)).fetchone()
        if row and row["cover_id"] and row["cover_id"] != capa_anterior:
            return {"cover_id": row["cover_id"]}
        if row and row["lease"] and row["started"] > stamp - 180:
            raise ErroDaAplicacao("A capa já está sendo preparada. Aguarde alguns segundos.", 409)
        obter_banco().execute("INSERT INTO illustrations(photo_id,started,lease) VALUES(?,?,?) "
                     "ON CONFLICT(photo_id) DO UPDATE SET started=excluded.started,lease=excluded.lease",
                     (photo_id, stamp, token))

    folder = Path(current_app.config["PHOTO_DIR"])
    filename = token + ".jpg"
    try:
        original = (folder / source["filename"]).read_bytes()
        raw = preparar_foto_de_catalogo(original)
        with Image.open(io.BytesIO(raw)) as image:
            image.convert("RGB").save(folder / filename, "JPEG", quality=90)
        with transacao():
            obter_banco().execute("INSERT INTO photos VALUES(?,?,?,?)", (token, filename, g.actor["id"], agora_utc()))
            saved = obter_banco().execute("UPDATE illustrations SET cover_id=?,lease=NULL WHERE photo_id=? AND lease=?",
                                 (token, photo_id, token))
            if not saved.rowcount:
                raise ValueError("Expired lease")
        return {"cover_id": token}
    except Exception as error:
        (folder / filename).unlink(missing_ok=True)
        obter_banco().execute("UPDATE illustrations SET lease=NULL WHERE photo_id=? AND lease=?", (photo_id, token))
        current_app.logger.exception("Falha ao preparar a capa da foto %s", photo_id)
        return {"cover_id": photo_id, "fallback": True}
