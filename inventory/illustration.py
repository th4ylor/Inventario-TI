"""Geração e cache de capas do catálogo com a API de imagens do Gemini."""

import base64
import io
import json
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from flask import current_app, g
from PIL import Image, UnidentifiedImageError

from .db import obter_banco, agora_utc, transacao
from .security import ErroDaAplicacao


PROMPT_DA_CAPA = """Edite a foto enviada para criar uma fotografia de catálogo quadrada.
Preserve exatamente o mesmo produto, incluindo forma, peças, conectores, etiquetas,
logotipos, cores e proporções. Não invente nem remova componentes. Remova apenas o
fundo e coloque o produto inteiro centralizado sobre um fundo liso cinza muito claro,
com iluminação suave e sombra discreta. Não inclua texto, decoração, mãos nem outros
objetos. Se algum detalhe não puder ser preservado, mantenha a foto original sem
alterações. Retorne somente a imagem editada."""


def gemini_disponivel():
    """Indica se a edição de capa está configurada no servidor."""
    return bool(current_app.config.get("GEMINI_API_KEY"))


def _solicitar_capa_ao_gemini(bytes_da_foto):
    chave = current_app.config.get("GEMINI_API_KEY", "").strip()
    if not chave:
        raise ErroDaAplicacao("A geração de capas não está configurada neste servidor.", 503)

    modelo = current_app.config.get("GEMINI_IMAGE_MODEL", "gemini-3.1-flash-image")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
    corpo = {
        "contents": [{
            "parts": [
                {"inlineData": {
                    "mimeType": "image/jpeg",
                    "data": base64.b64encode(bytes_da_foto).decode("ascii"),
                }},
                {"text": PROMPT_DA_CAPA},
            ]
        }],
        "generationConfig": {
            "responseModalities": ["IMAGE"],
            "imageConfig": {"aspectRatio": "1:1", "imageSize": "1K"},
        },
    }
    requisicao = urllib.request.Request(
        url,
        data=json.dumps(corpo).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": chave},
        method="POST",
    )
    tempo_limite = current_app.config.get("GEMINI_IMAGE_TIMEOUT", 120)
    try:
        with urllib.request.urlopen(requisicao, timeout=tempo_limite) as resposta:
            dados = json.loads(resposta.read())
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as erro:
        current_app.logger.warning("A API de imagens do Gemini não concluiu a capa: %s", erro)
        raise RuntimeError("A API do Gemini não concluiu a geração da capa.") from erro

    for candidato in dados.get("candidates", []):
        for parte in candidato.get("content", {}).get("parts", []):
            imagem = parte.get("inlineData") or parte.get("inline_data")
            if imagem and imagem.get("data"):
                try:
                    return base64.b64decode(imagem["data"], validate=True)
                except (ValueError, TypeError) as erro:
                    raise RuntimeError("O Gemini retornou uma imagem inválida.") from erro
    raise RuntimeError("O Gemini não retornou uma imagem para a capa.")


def _normalizar_imagem(bytes_da_imagem):
    """Valida a saída da API e a armazena como JPEG compatível com /photos."""
    try:
        with Image.open(io.BytesIO(bytes_da_imagem)) as imagem_original:
            if imagem_original.width * imagem_original.height > 20_000_000:
                raise ValueError("Imagem de saída muito grande")
            imagem = imagem_original.convert("RGB")
            imagem.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
            buffer = io.BytesIO()
            imagem.save(buffer, format="JPEG", quality=90, optimize=True)
            return buffer.getvalue()
    except (UnidentifiedImageError, OSError) as erro:
        raise RuntimeError("O Gemini retornou um arquivo que não é uma imagem válida.") from erro


def gerar_capa_fotografica(photo_id, capa_anterior=None):
    source = obter_banco().execute("SELECT filename FROM photos WHERE id=?", (photo_id,)).fetchone()
    if not source:
        raise ErroDaAplicacao("Foto não encontrada.", 404)
    if not gemini_disponivel():
        raise ErroDaAplicacao("A chave do Gemini não está configurada neste servidor.", 503)

    stamp, token = int(time.time()), uuid.uuid4().hex
    with transacao():
        row = obter_banco().execute("SELECT * FROM illustrations WHERE photo_id=?", (photo_id,)).fetchone()
        if row and row["cover_id"] and row["cover_id"] != capa_anterior:
            return {"cover_id": row["cover_id"]}
        if row and row["lease"] and row["started"] > stamp - 180:
            raise ErroDaAplicacao("A capa já está sendo preparada. Aguarde alguns segundos.", 409)
        obter_banco().execute(
            "INSERT INTO illustrations(photo_id,started,lease) VALUES(?,?,?) "
            "ON CONFLICT(photo_id) DO UPDATE SET started=excluded.started,lease=excluded.lease",
            (photo_id, stamp, token),
        )

    folder = Path(current_app.config["PHOTO_DIR"])
    filename = token + ".jpg"
    try:
        original = (folder / source["filename"]).read_bytes()
        capa = _normalizar_imagem(_solicitar_capa_ao_gemini(original))
        (folder / filename).write_bytes(capa)
        with transacao():
            obter_banco().execute(
                "INSERT INTO photos VALUES(?,?,?,?)",
                (token, filename, g.actor["id"], agora_utc()),
            )
            saved = obter_banco().execute(
                "UPDATE illustrations SET cover_id=?,lease=NULL WHERE photo_id=? AND lease=?",
                (token, photo_id, token),
            )
            if not saved.rowcount:
                raise RuntimeError("A solicitação de capa expirou.")
        return {"cover_id": token}
    except Exception as erro:
        (folder / filename).unlink(missing_ok=True)
        obter_banco().execute(
            "UPDATE illustrations SET lease=NULL WHERE photo_id=? AND lease=?",
            (photo_id, token),
        )
        current_app.logger.exception("Falha ao preparar a capa do Gemini para a foto %s", photo_id)
        if isinstance(erro, ErroDaAplicacao):
            raise
        raise ErroDaAplicacao(
            "Não foi possível preparar a capa com o Gemini. Verifique a chave, a cota da API e tente novamente.",
            502,
        ) from erro
