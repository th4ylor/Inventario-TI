import base64
import csv
import hashlib
import io
import json
import os
import secrets
import sqlite3
import uuid
import warnings
from pathlib import Path
from flask import (
    Flask,
    Response,
    g,
    jsonify,
    request,
    send_file,
    send_from_directory,
    session,
)
from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.exceptions import HTTPException
from werkzeug.security import generate_password_hash
from . import domain, vision
from .db import fechar_banco, obter_banco, inicializar_banco, agora_utc, transacao
from .security import (
    ErroDaAplicacao,
    exigir_permissao,
    iniciar_sessao,
    ler_corpo_json,
    obter_token_csrf,
    proteger_mutacao,
    registrar_auditoria,
    autenticar_usuario,
    criar_usuario,
    validar_token_csrf,
)

RAIZ_DO_PROJETO = Path(__file__).resolve().parent.parent
ROTAS_PUBLICAS_DA_API = {
    "/api/public-status",
    "/api/auth/login",
    "/api/auth/setup",
}


def create_app(configuracoes_sobrescritas=None):
    """Cria a aplicação Flask e configura suas rotas, segurança e banco de dados."""
    diretorio_de_dados = Path(os.environ.get("DATA_DIR", RAIZ_DO_PROJETO / "data"))
    configuracao = {
        "DATA_DIR": str(diretorio_de_dados),
        "DATABASE": str(diretorio_de_dados / "inventory.sqlite3"),
        "PHOTO_DIR": str(diretorio_de_dados / "photos"),
        "APP_ENV": os.environ.get("APP_ENV", "development"),
        "SECRET_KEY": os.environ.get("SECRET_KEY", ""),
        "MAX_CONTENT_LENGTH": 12 * 1024 * 1024,
        "SESSION_COOKIE_NAME": "inventory_session",
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_SECURE": os.environ.get("APP_ENV") == "production",
        "TRUSTED_HOSTS": os.environ.get(
            "TRUSTED_HOSTS", "localhost,127.0.0.1,[::1]"
        ).split(","),
        "INTEGRATION_ENABLED": os.environ.get("INTEGRATION_ENABLED") == "1",
        "INTEGRATION_ONLY": os.environ.get("INTEGRATION_ONLY") == "1",
        "INTEGRATION_SHARED_KEY": os.environ.get("INTEGRATION_SHARED_KEY", ""),
        "PUBLIC_URL": os.environ.get("PUBLIC_URL", "http://127.0.0.1:8790"),
        "ERP_PUBLIC_URL": os.environ.get(
            "ERP_PUBLIC_URL", "https://app.casanova.imb.br/inventario_ti"
        ),
        "GROQ_API_KEY": os.getenv("GROQ_API_KEY", ""),
        "GROQ_MODEL": os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b"),
        "OPENAI_API_KEY": os.environ.get("OPENAI_API_KEY", ""),
        "OPENAI_MODEL": os.environ.get("OPENAI_MODEL", "gpt-5.4-mini"),
        "SMTP_HOST": os.environ.get("SMTP_HOST", ""),
        "SMTP_PORT": int(os.environ.get("SMTP_PORT", "587")),
        "SMTP_SECURITY": os.environ.get("SMTP_SECURITY", "starttls"),
        "SMTP_USER": os.environ.get("SMTP_USER", ""),
        "SMTP_PASSWORD": os.environ.get("SMTP_PASSWORD", ""),
        "ALERT_FROM": os.environ.get("ALERT_FROM", ""),
        "ALERT_TO": os.environ.get("ALERT_TO", ""),
    }
    configuracao.update(configuracoes_sobrescritas or {})
    if configuracao["APP_ENV"] == "production":
        configuracao["SESSION_COOKIE_SECURE"] = True
    if configuracao["APP_ENV"] == "production" and len(configuracao["SECRET_KEY"]) < 32:
        raise RuntimeError("Produção exige SECRET_KEY aleatória com pelo menos 32 caracteres.")
    if configuracao["INTEGRATION_ONLY"] and not configuracao["INTEGRATION_ENABLED"]:
        raise RuntimeError("INTEGRATION_ONLY exige INTEGRATION_ENABLED.")
    if configuracao["INTEGRATION_ENABLED"] and len(configuracao["INTEGRATION_SHARED_KEY"]) < 32:
        raise RuntimeError("Integração exige chave compartilhada com pelo menos 32 caracteres.")
    Path(configuracao["DATA_DIR"]).mkdir(parents=True, exist_ok=True)
    Path(configuracao["PHOTO_DIR"]).mkdir(parents=True, exist_ok=True)
    if not configuracao["SECRET_KEY"]:
        arquivo_da_chave = Path(configuracao["DATA_DIR"]) / "session.key"
        if not arquivo_da_chave.exists():
            try:
                with arquivo_da_chave.open("x", encoding="ascii") as arquivo_de_saida:
                    arquivo_de_saida.write(secrets.token_hex(48))
            except FileExistsError:
                pass
        configuracao["SECRET_KEY"] = arquivo_da_chave.read_text(encoding="ascii").strip()
    configuracao["DUMMY_PASSWORD_HASH"] = generate_password_hash(secrets.token_urlsafe(32))
    aplicacao = Flask(__name__, static_folder=str(RAIZ_DO_PROJETO / "web"), static_url_path="/static")
    aplicacao.config.update(configuracao)
    inicializar_banco(aplicacao.config["DATABASE"])
    aplicacao.teardown_appcontext(fechar_banco)

    @aplicacao.before_request
    def autorizar_solicitacao():
        eh_solicitacao_da_api = request.path.startswith("/api/")
        eh_rota_publica = request.path in ROTAS_PUBLICAS_DA_API
        if eh_solicitacao_da_api and not eh_rota_publica:
            autenticar_usuario()
            exigir_permissao("read")

    @aplicacao.after_request
    def definir_cabecalhos_http(resposta):
        resposta.headers["X-Content-Type-Options"] = "nosniff"
        resposta.headers["Referrer-Policy"] = "same-origin"
        resposta.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data: blob:; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'self'; base-uri 'none'; form-action 'self'"
        resposta.headers["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=()"
        resposta.headers["Cache-Control"] = "no-store" if not request.path.startswith("/static/") else "no-cache"
        return resposta

    @aplicacao.errorhandler(ErroDaAplicacao)
    def responder_erro_da_aplicacao(erro):
        return jsonify(error=erro.mensagem), erro.codigo_http

    @aplicacao.errorhandler(sqlite3.IntegrityError)
    def responder_conflito_integridade(erro):
        return jsonify(error="Código, número de série ou nome já cadastrado; confira os dados."), 409

    @aplicacao.errorhandler(Exception)
    def tratar_erro_nao_previsto(erro):
        if isinstance(erro, HTTPException):
            return jsonify(error="Requisição inválida ou recurso não encontrado."), erro.code
        aplicacao.logger.error("Falha de operação: %s", type(erro).__name__)
        return jsonify(error="Não foi possível concluir a operação. Tente novamente."), 500

    @aplicacao.get("/")
    def mostrar_pagina_inicial():
        return send_from_directory(RAIZ_DO_PROJETO / "web", "index.html")

    @aplicacao.get("/app.css")
    def servir_css_legado():
        return send_from_directory(RAIZ_DO_PROJETO / "web", "app.css", mimetype="text/css")

    @aplicacao.get("/health")
    def verificar_status_servidor():
        obter_banco().execute("SELECT 1")
        return {"status": "ok"}

    @aplicacao.get("/api/public-status")
    def consultar_status_publico():
        configuracao_permitida = aplicacao.config["APP_ENV"] == "development" and request.remote_addr in ("127.0.0.1", "::1") and not aplicacao.config["INTEGRATION_ONLY"]
        return {"setup_required": configuracao_permitida and not obter_banco().execute("SELECT 1 FROM users LIMIT 1").fetchone(), "csrf": obter_token_csrf(), "integration_only": aplicacao.config["INTEGRATION_ONLY"]}

    @aplicacao.post("/api/auth/setup")
    def configurar_acesso_inicial():
        validar_token_csrf()
        if aplicacao.config["APP_ENV"] != "development" or request.remote_addr not in ("127.0.0.1", "::1") or aplicacao.config["INTEGRATION_ONLY"]:
            raise ErroDaAplicacao("Primeiro acesso disponível somente no computador local em desenvolvimento.", 403)
        dados = ler_corpo_json()
        with transacao():
            if obter_banco().execute("SELECT 1 FROM users LIMIT 1").fetchone():
                raise ErroDaAplicacao("O administrador já foi configurado.", 409)
            criar_usuario(dados.get("username"), dados.get("name"), dados.get("password"))
        iniciar_sessao(dados)
        return {"message": "Administrador criado.", "csrf": obter_token_csrf()}, 201

    @aplicacao.post("/api/auth/login")
    def iniciar_acesso():
        if aplicacao.config["INTEGRATION_ONLY"]:
            raise ErroDaAplicacao("Entre pelo Casa Nova.", 403)
        iniciar_sessao(ler_corpo_json())
        return {"message": "Acesso autorizado.", "csrf": obter_token_csrf()}

    @aplicacao.post("/api/auth/logout")
    def encerrar_acesso():
        token_de_sessao = session.get("sid", "")
        obter_banco().execute("DELETE FROM sessions WHERE token_hash=?", (hashlib.sha256(token_de_sessao.encode()).hexdigest(),))
        session.clear()
        return {"message": "Sessão encerrada."}

    @aplicacao.get("/api/session")
    def consultar_usuario_atual():
        return {"user": g.actor, "csrf": obter_token_csrf() if g.actor["source"] == "local" else None,
                "features": {"gallery": True, "vision": bool(aplicacao.config["GROQ_API_KEY"] or aplicacao.config["OPENAI_API_KEY"]), "email": bool(aplicacao.config["SMTP_HOST"] and aplicacao.config["ALERT_FROM"] and aplicacao.config["ALERT_TO"]), "integration": aplicacao.config["INTEGRATION_ENABLED"]},
                "ticket_url": "/chamado_claude/ti?id_chamado=" if g.actor["source"] == "erp" else None}

    @aplicacao.get("/api/locations")
    def listar_localizacoes_api():
        return {"locations": domain.listar_localizacoes()}

    @aplicacao.get("/api/providers")
    def listar_prestadores_api():
        consulta = request.args.get("q", "").strip()[:200]
        situacao = request.args.get("status", "").strip()
        if situacao and situacao not in ("recommended", "unrated", "not_recommended"):
            raise ErroDaAplicacao("Filtro de situação inválido.")
        sql = "SELECT * FROM providers WHERE (?='' OR name LIKE ? OR service_type LIKE ? OR contact LIKE ?) AND (?='' OR status=?) ORDER BY CASE status WHEN 'not_recommended' THEN 0 WHEN 'recommended' THEN 1 ELSE 2 END, name COLLATE NOCASE"
        termo = "%" + consulta.replace("%", "\\%").replace("_", "\\_") + "%"
        registros = obter_banco().execute(sql, (consulta, termo, termo, termo, situacao, situacao)).fetchall()
        return {"providers": [dict(registro) for registro in registros]}

    @aplicacao.post("/api/providers")
    @proteger_mutacao("write")
    def criar_prestador_api():
        dados = ler_corpo_json()
        nome = domain.ler_texto(dados, "name", 120, True)
        servico = domain.ler_texto(dados, "service_type", 160, True)
        contato = domain.ler_texto(dados, "contact", 240, False)
        preco = domain.ler_texto(dados, "usual_price", 160, False)
        observacoes = domain.ler_texto(dados, "notes", 2000, False)
        avaliacao = dados.get("rating")
        if avaliacao == "": avaliacao = None
        if avaliacao is not None and (isinstance(avaliacao, bool) or not isinstance(avaliacao, int) or not 1 <= avaliacao <= 5):
            raise ErroDaAplicacao("A avaliação deve ser de 1 a 5 estrelas ou ficar sem avaliação.")
        situacao = dados.get("status", "unrated")
        if situacao not in ("recommended", "unrated", "not_recommended"):
            raise ErroDaAplicacao("Situação do prestador inválida.")
        agora, ator = agora_utc(), g.actor["name"]
        id_prestador = obter_banco().execute("INSERT INTO providers(name,contact,service_type,usual_price,rating,status,notes,created_by,updated_by,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)", (nome, contato, servico, preco, avaliacao, situacao, observacoes, ator, ator, agora, agora)).lastrowid
        registrar_auditoria("provider_created", id_prestador, {"name": nome, "status": situacao})
        return {"id": id_prestador, "message": "Prestador cadastrado."}, 201

    @aplicacao.patch("/api/providers/<int:provider_id>")
    @proteger_mutacao("write")
    def atualizar_prestador_api(provider_id):
        atual = obter_banco().execute("SELECT * FROM providers WHERE id=?", (provider_id,)).fetchone()
        if not atual: raise ErroDaAplicacao("Prestador não encontrado.", 404)
        dados = ler_corpo_json()
        nome = domain.ler_texto(dados, "name", 120, True) if "name" in dados else atual["name"]
        servico = domain.ler_texto(dados, "service_type", 160, True) if "service_type" in dados else atual["service_type"]
        contato = domain.ler_texto(dados, "contact", 240, False) if "contact" in dados else atual["contact"]
        preco = domain.ler_texto(dados, "usual_price", 160, False) if "usual_price" in dados else atual["usual_price"]
        notas = domain.ler_texto(dados, "notes", 2000, False) if "notes" in dados else atual["notes"]
        avaliacao = dados.get("rating", atual["rating"])
        if avaliacao == "": avaliacao = None
        if avaliacao is not None and (isinstance(avaliacao, bool) or not isinstance(avaliacao, int) or not 1 <= avaliacao <= 5): raise ErroDaAplicacao("A avaliação deve ser de 1 a 5 estrelas ou ficar sem avaliação.")
        situacao = dados.get("status", atual["status"])
        if situacao not in ("recommended", "unrated", "not_recommended"): raise ErroDaAplicacao("Situação do prestador inválida.")
        obter_banco().execute("UPDATE providers SET name=?,contact=?,service_type=?,usual_price=?,rating=?,status=?,notes=?,updated_by=?,updated_at=? WHERE id=?", (nome, contato, servico, preco, avaliacao, situacao, notas, g.actor["name"], agora_utc(), provider_id))
        registrar_auditoria("provider_changed", provider_id, {"name": nome, "status": situacao})
        return {"message": "Cadastro do prestador atualizado."}

    @aplicacao.post("/api/locations")
    @proteger_mutacao("write")
    def criar_localizacao_api():
        dados = ler_corpo_json()
        nome = domain.ler_texto(dados, "name", 100, True)
        localizacao_pai = (
            domain.validar_localizacao(dados["parent_id"])
            if dados.get("parent_id") is not None
            else None
        )
        disponivel = dados.get("usable", True)
        if not isinstance(disponivel, bool):
            raise ErroDaAplicacao("Disponibilidade da localização inválida.")
        if disponivel and localizacao_pai and not obter_banco().execute("SELECT usable FROM locations WHERE id=?", (localizacao_pai,)).fetchone()[0]:
            disponivel = False
        id_da_localizacao = obter_banco().execute("INSERT INTO locations(name,parent_id,usable,created_at) VALUES(?,?,?,?)", (nome, localizacao_pai, int(disponivel), agora_utc())).lastrowid
        registrar_auditoria("location_created", id_da_localizacao, {"name": nome, "usable": disponivel})
        return {"id": id_da_localizacao, "message": "Localização cadastrada."}, 201

    @aplicacao.get("/api/items")
    def listar_itens_api():
        consulta, categoria = request.args.get("q", "")[:200], request.args.get("category", "")[:80]
        itens = domain.listar_itens(consulta, categoria, request.args.get("low") == "1")
        pagina = max(1, min(request.args.get("page", 1, type=int), 100000))
        return {"items": itens[(pagina-1)*100:pagina*100], "total": len(itens), "page": pagina, "pages": max(1, (len(itens)+99)//100)}

    @aplicacao.get("/api/items/<int:item_id>")
    def detalhar_item(item_id):
        domain.buscar_item_ou_erro(item_id)
        item = next(row for row in domain.listar_itens() if row["id"] == item_id)
        return {"item": item, "photo_ids": domain.listar_fotos(item), "assets": [dict(row) for row in obter_banco().execute("SELECT * FROM assets WHERE item_id=? ORDER BY state,tag", (item_id,))],
                "balances": [dict(row) for row in obter_banco().execute("SELECT b.*,l.name,l.usable FROM balances b JOIN locations l ON l.id=b.location_id WHERE item_id=?", (item_id,))],
                "loans": [dict(row) for row in obter_banco().execute("SELECT * FROM loans WHERE item_id=? AND quantity>returned ORDER BY id DESC", (item_id,))], "movements": domain.listar_movimentacoes(item_id, 40)}

    @aplicacao.post("/api/items")
    @proteger_mutacao("write")
    def criar_item_api():
        return domain.cadastrar_item(ler_corpo_json())

    @aplicacao.patch("/api/items/<int:item_id>")
    @proteger_mutacao("write")
    def atualizar_item_api(item_id):
        return domain.atualizar_item(item_id, ler_corpo_json())

    @aplicacao.delete("/api/items/<int:item_id>")
    def excluir_item_api(item_id):
        arquivos_de_fotos = []

        @proteger_mutacao("write")
        def executar_exclusao():
            resposta, arquivos = domain.excluir_item(item_id)
            arquivos_de_fotos.extend(arquivos)
            return resposta

        resposta = executar_exclusao()
        pasta_de_fotos = Path(aplicacao.config["PHOTO_DIR"]).resolve()
        for nome_do_arquivo in arquivos_de_fotos:
            caminho_da_foto = (pasta_de_fotos / nome_do_arquivo).resolve()
            if caminho_da_foto.parent == pasta_de_fotos:
                try:
                    caminho_da_foto.unlink(missing_ok=True)
                except OSError:
                    aplicacao.logger.warning("Não foi possível remover um arquivo de foto excluído do banco.")
        return resposta

    @aplicacao.post("/api/items/<int:item_id>/movements")
    @proteger_mutacao("move")
    def movimentar_item_api(item_id):
        return domain.movimentar_item(item_id, ler_corpo_json())

    @aplicacao.get("/api/movements")
    def listar_movimentacoes_api():
        if request.args.get("view") == "pending":
            return {"deliveries": domain.listar_devolucoes_pendentes()}
        return {"movements": domain.listar_movimentacoes(limite=300)}

    @aplicacao.get("/api/lookup")
    def localizar_item_por_codigo():
        codigo = request.args.get("code", "").strip()[:180]
        patrimonio = obter_banco().execute("SELECT id,item_id FROM assets WHERE tag=? COLLATE NOCASE OR serial=? COLLATE NOCASE", (codigo, codigo)).fetchone()
        if patrimonio:
            return {"item_id": patrimonio["item_id"], "asset_id": patrimonio["id"]}
        item = obter_banco().execute("SELECT id FROM items WHERE sku=?", (codigo,)).fetchone()
        if not item:
            raise ErroDaAplicacao("Código não encontrado. Confira o patrimônio, série ou código do item.", 404)
        return {"item_id": item["id"]}

    @aplicacao.get("/api/alerts")
    def listar_alertas_api():
        return {"alerts": [dict(row) for row in obter_banco().execute("SELECT a.*,i.name,i.sku,i.unit,i.minimum,i.target,MAX(0,i.target-a.available) replenish FROM alerts a JOIN items i ON i.id=a.item_id WHERE a.resolved_at IS NULL ORDER BY a.available,a.opened_at")],
                "email_pending": obter_banco().execute("SELECT COUNT(*) FROM deliveries WHERE status IN ('pending','failed')").fetchone()[0]}

    @aplicacao.post("/api/alerts/<int:alert_id>/acknowledge")
    @proteger_mutacao("move")
    def registrar_ciencia_do_alerta(alert_id):
        if not obter_banco().execute("UPDATE alerts SET acknowledged_by=?,acknowledged_at=? WHERE id=? AND resolved_at IS NULL", (g.actor["id"], agora_utc(), alert_id)).rowcount:
            raise ErroDaAplicacao("Alerta não encontrado ou já resolvido.", 404)
        registrar_auditoria("alert_acknowledged", alert_id)
        return {"message": "Ciência registrada. O alerta será resolvido após a reposição."}

    @aplicacao.get("/api/summary")
    def obter_resumo_do_estoque():
        linhas_do_resumo = obter_banco().execute("""
            WITH balance_totals AS (
                SELECT b.item_id, SUM(b.quantity) stored,
                       SUM(CASE WHEN l.usable=1 THEN b.quantity ELSE 0 END) available
                FROM balances b JOIN locations l ON l.id=b.location_id GROUP BY b.item_id
            ), asset_totals AS (
                SELECT a.item_id,
                       SUM(CASE WHEN a.state='available' AND l.usable=1 THEN 1 ELSE 0 END) available,
                       SUM(CASE WHEN a.state='in_use' THEN 1 ELSE 0 END) assigned,
                       SUM(CASE WHEN a.state='maintenance' THEN 1 ELSE 0 END) maintenance,
                       SUM(CASE WHEN a.state='in_use' AND a.due_date<date('now','-3 hours') THEN 1 ELSE 0 END) overdue
                FROM assets a LEFT JOIN locations l ON l.id=a.location_id GROUP BY a.item_id
            ), loan_totals AS (
                SELECT item_id, SUM(quantity-returned) assigned,
                       SUM(CASE WHEN quantity>returned THEN 1 ELSE 0 END) active,
                       SUM(CASE WHEN quantity>returned AND due_date<date('now','-3 hours') THEN 1 ELSE 0 END) overdue
                FROM loans GROUP BY item_id
            ), item_totals AS (
                SELECT i.id, i.unit, i.minimum,
                       CASE WHEN i.mode='bulk' THEN COALESCE(b.available,0) ELSE COALESCE(a.available,0) END available,
                       CASE WHEN i.mode='bulk' THEN COALESCE(ln.assigned,0) ELSE COALESCE(a.assigned,0) END assigned,
                       COALESCE(a.maintenance,0) maintenance,
                       COALESCE(ln.active,0)+COALESCE(a.assigned,0) active_loans,
                       COALESCE(ln.overdue,0)+COALESCE(a.overdue,0) overdue
                FROM items i LEFT JOIN balance_totals b ON b.item_id=i.id
                LEFT JOIN asset_totals a ON a.item_id=i.id LEFT JOIN loan_totals ln ON ln.item_id=i.id
            )
            SELECT unit, COUNT(*) catalog_count, SUM(available) available,
                   SUM(assigned) assigned, SUM(maintenance) maintenance,
                   SUM(available>0) available_items, SUM(active_loans) active_loans,
                   SUM(available<=minimum) low_count, SUM(available=0) empty_count,
                   SUM(overdue) overdue
            FROM item_totals GROUP BY unit
        """).fetchall()
        return {"catalog_count": sum(linha["catalog_count"] for linha in linhas_do_resumo),
                "available_by_unit": {linha["unit"]: linha["available"] for linha in linhas_do_resumo},
                "assigned_by_unit": {linha["unit"]: linha["assigned"] for linha in linhas_do_resumo},
                "maintenance": sum(linha["maintenance"] for linha in linhas_do_resumo),
                "available_items": sum(linha["available_items"] for linha in linhas_do_resumo),
                "active_loans": sum(linha["active_loans"] for linha in linhas_do_resumo),
                "low_count": sum(linha["low_count"] for linha in linhas_do_resumo),
                "empty_count": sum(linha["empty_count"] for linha in linhas_do_resumo),
                "recent": domain.listar_movimentacoes(limite=6),
                "categories": [categoria["name"] for categoria in domain.listar_categorias()],
                "overdue": sum(linha["overdue"] for linha in linhas_do_resumo)}

    @aplicacao.post("/api/photos")
    @proteger_mutacao("write")
    def armazenar_foto():
        dados_codificados = ler_corpo_json().get("data_url", "")
        if not isinstance(dados_codificados, str) or not dados_codificados.startswith(("data:image/jpeg;base64,", "data:image/png;base64,", "data:image/webp;base64,")) or len(dados_codificados) > 11_200_000:
            raise ErroDaAplicacao("Envie uma imagem JPEG, PNG ou WebP de até 8 MB.")
        try:
            bytes_da_foto = base64.b64decode(dados_codificados.split(",", 1)[1], validate=True)
            if len(bytes_da_foto) > 8 * 1024 * 1024:
                raise ValueError()
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(bytes_da_foto)) as imagem_original:
                    if imagem_original.width * imagem_original.height > 20_000_000 or imagem_original.format not in ("JPEG", "PNG", "WEBP"):
                        raise ValueError()
                    imagem = ImageOps.exif_transpose(imagem_original).convert("RGB")
                    imagem.thumbnail((2400, 2400))
                    imagem_processada = io.BytesIO()
                    imagem.save(imagem_processada, format="JPEG", quality=90)
        except (ValueError, OSError, UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning):
            raise ErroDaAplicacao("Imagem inválida, muito grande ou não suportada.")
        id_da_foto = uuid.uuid4().hex
        nome_do_arquivo = id_da_foto + ".jpg"
        (Path(aplicacao.config["PHOTO_DIR"]) / nome_do_arquivo).write_bytes(imagem_processada.getvalue())
        obter_banco().execute("INSERT INTO photos VALUES(?,?,?,?)", (id_da_foto, nome_do_arquivo, g.actor["id"], agora_utc()))
        registrar_auditoria("photo_uploaded", id_da_foto)
        return {"id": id_da_foto}, 201

    @aplicacao.get("/api/photos/<photo_id>")
    def obter_foto(photo_id):
        foto = obter_banco().execute("SELECT filename FROM photos WHERE id=?", (photo_id,)).fetchone()
        if not foto:
            raise ErroDaAplicacao("Foto não encontrada.", 404)
        return send_from_directory(aplicacao.config["PHOTO_DIR"], foto["filename"], mimetype="image/jpeg")

    @aplicacao.post("/api/photos/<photo_id>/analyze")
    def analisar_foto_api(photo_id):
        exigir_permissao("write")
        return vision.analisar_foto(photo_id, g.actor["id"])

    @aplicacao.get("/api/photos/<photo_id>/analysis")
    def consultar_analise_api(photo_id):
        exigir_permissao("write")
        return vision.consultar_analise(photo_id)

    @aplicacao.get("/api/items/<int:item_id>/qr")
    def gerar_codigo_qr(item_id):
        domain.buscar_item_ou_erro(item_id)
        import qrcode
        id_do_patrimonio = request.args.get("asset_id", type=int)
        if id_do_patrimonio and not obter_banco().execute("SELECT 1 FROM assets WHERE id=? AND item_id=?", (id_do_patrimonio, item_id)).fetchone():
            raise ErroDaAplicacao("Equipamento não encontrado.", 404)
        endereco_publico = aplicacao.config["ERP_PUBLIC_URL"] if g.actor["source"] == "erp" else aplicacao.config["PUBLIC_URL"]
        endereco_publico += ("&" if "?" in endereco_publico else "?") + "item=" + str(item_id)
        if id_do_patrimonio:
            endereco_publico += "&asset=" + str(id_do_patrimonio)
        arquivo_de_saida = io.BytesIO()
        qrcode.make(endereco_publico).save(arquivo_de_saida, format="PNG")
        arquivo_de_saida.seek(0)
        return send_file(arquivo_de_saida, mimetype="image/png")

    @aplicacao.get("/api/export")
    def exportar_catalogo_csv():
        arquivo_de_saida = io.StringIO(newline="")
        arquivo_de_saida.write("\ufeff")
        gravador_csv = csv.writer(arquivo_de_saida, delimiter=";")
        gravador_csv.writerow(["Código", "Nome", "Categoria", "Fabricante", "Modelo", "Controle", "Disponível", "Em uso", "Em manutenção", "Mínimo", "Meta"])
        for item in domain.listar_itens():
            valores = [item[chave] for chave in ("sku", "name", "category", "manufacturer", "model", "mode", "available", "assigned", "maintenance", "minimum", "target")]
            gravador_csv.writerow(["'" + valor if isinstance(valor, str) and valor.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")) else valor for valor in valores])
        return Response(arquivo_de_saida.getvalue(), mimetype="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="inventario-ti.csv"'})

    @aplicacao.get("/api/users")
    def listar_usuarios_api():
        exigir_permissao("admin")
        return {"users": [dict(row) for row in obter_banco().execute("SELECT id,username,name,role,active FROM users ORDER BY name")]}

    @aplicacao.get("/api/categories")
    def listar_categorias_api():
        exigir_permissao("admin")
        return {"categories": domain.listar_categorias(incluir_inativas=True)}

    @aplicacao.post("/api/categories")
    @proteger_mutacao("admin")
    def criar_categoria_api():
        nome = domain.ler_texto(ler_corpo_json(), "name", 80, True)
        if obter_banco().execute("SELECT 1 FROM categories WHERE name=? COLLATE NOCASE", (nome,)).fetchone():
            raise ErroDaAplicacao("Já existe uma categoria com esse nome.", 409)
        id_categoria = obter_banco().execute(
            "INSERT INTO categories(name,created_at) VALUES(?,?)", (nome, agora_utc())
        ).lastrowid
        registrar_auditoria("category_created", id_categoria, {"name": nome})
        return {"id": id_categoria, "message": "Categoria adicionada."}, 201

    @aplicacao.patch("/api/categories/<int:category_id>")
    @proteger_mutacao("admin")
    def atualizar_categoria_api(category_id):
        categoria = obter_banco().execute("SELECT * FROM categories WHERE id=?", (category_id,)).fetchone()
        if not categoria:
            raise ErroDaAplicacao("Categoria não encontrada.", 404)
        dados = ler_corpo_json()
        nome = domain.ler_texto(dados, "name", 80, True) if "name" in dados else categoria["name"]
        ativo = dados.get("active", bool(categoria["active"]))
        if not isinstance(ativo, bool):
            raise ErroDaAplicacao("Situação da categoria inválida.")
        duplicada = obter_banco().execute(
            "SELECT 1 FROM categories WHERE name=? COLLATE NOCASE AND id<>?", (nome, category_id)
        ).fetchone()
        if duplicada:
            raise ErroDaAplicacao("Já existe uma categoria com esse nome.", 409)
        if categoria["active"] and not ativo and obter_banco().execute(
            "SELECT 1 FROM items WHERE category=? COLLATE NOCASE LIMIT 1", (categoria["name"],)
        ).fetchone():
            raise ErroDaAplicacao("A categoria está em uso. Renomeie-a ou reclassifique os itens antes de desativá-la.", 409)
        if nome != categoria["name"]:
            obter_banco().execute("UPDATE items SET category=?,updated_at=? WHERE category=? COLLATE NOCASE", (nome, agora_utc(), categoria["name"]))
        obter_banco().execute("UPDATE categories SET name=?,active=? WHERE id=?", (nome, int(ativo), category_id))
        registrar_auditoria("category_changed", category_id, {"name": nome, "active": ativo})
        return {"message": "Categoria atualizada."}

    @aplicacao.post("/api/users")
    @proteger_mutacao("admin")
    def criar_usuario_api():
        dados = ler_corpo_json()
        id_do_usuario = criar_usuario(dados.get("username"), dados.get("name"), dados.get("password"), dados.get("role", "viewer"))
        registrar_auditoria("user_created", id_do_usuario, {"role": dados.get("role", "viewer")})
        return {"id": id_do_usuario, "message": "Usuário criado."}, 201

    @aplicacao.patch("/api/users/<int:user_id>")
    @proteger_mutacao("admin")
    def atualizar_usuario_api(user_id):
        dados = ler_corpo_json()
        usuario_atual = obter_banco().execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        if not usuario_atual:
            raise ErroDaAplicacao("Usuário não encontrado.", 404)
        ativo = dados.get("active", bool(usuario_atual["active"]))
        perfil = dados.get("role", usuario_atual["role"])
        if not isinstance(ativo, bool) or perfil not in ("admin", "operator", "viewer"):
            raise ErroDaAplicacao("Perfil ou situação inválidos.")
        if usuario_atual["role"] == "admin" and usuario_atual["active"] and (not ativo or perfil != "admin") and obter_banco().execute("SELECT COUNT(*) FROM users WHERE role='admin' AND active=1").fetchone()[0] <= 1:
            raise ErroDaAplicacao("Mantenha pelo menos um administrador ativo.", 409)
        obter_banco().execute("UPDATE users SET active=?,role=? WHERE id=?", (int(ativo), perfil, user_id))
        obter_banco().execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
        registrar_auditoria("user_changed", user_id, {"role": perfil, "active": ativo})
        return {"message": "Usuário atualizado; sessões anteriores revogadas."}

    return aplicacao
