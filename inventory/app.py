import base64
import csv
import hashlib
import io
import json
import os
import secrets
import sqlite3
import time
import uuid
import warnings
from pathlib import Path
from flask import Flask, g, jsonify, request, send_from_directory, send_file, session, Response
from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.exceptions import HTTPException
from werkzeug.security import generate_password_hash
from . import domain, vision, illustration
from .db import db, init_db, close_db, now, transaction
from .security import Problem, authenticate, require, mutate, audit, body, csrf, validate_csrf, create_user, login

ROOT = Path(__file__).resolve().parent.parent


def create_app(overrides=None):
    data_dir = Path(os.environ.get("DATA_DIR", ROOT / "data"))
    settings = {"DATA_DIR": str(data_dir), "DATABASE": str(data_dir / "inventory.sqlite3"),
        "PHOTO_DIR": str(data_dir / "photos"), "APP_ENV": os.environ.get("APP_ENV", "development"),
        "SECRET_KEY": os.environ.get("SECRET_KEY", ""), "MAX_CONTENT_LENGTH": 12 * 1024 * 1024,
        "SESSION_COOKIE_NAME": "inventory_session", "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax", "SESSION_COOKIE_SECURE": os.environ.get("APP_ENV") == "production",
        "TRUSTED_HOSTS": os.environ.get("TRUSTED_HOSTS", "localhost,127.0.0.1,[::1]").split(","),
        "INTEGRATION_ENABLED": os.environ.get("INTEGRATION_ENABLED") == "1",
        "INTEGRATION_ONLY": os.environ.get("INTEGRATION_ONLY") == "1",
        "INTEGRATION_SHARED_KEY": os.environ.get("INTEGRATION_SHARED_KEY", ""),
        "PUBLIC_URL": os.environ.get("PUBLIC_URL", "http://127.0.0.1:8790"),
        "ERP_PUBLIC_URL": os.environ.get("ERP_PUBLIC_URL", "https://app.casanova.imb.br/inventario_ti"),
        "GROQ_API_KEY": os.getenv("GROQ_API_KEY", ""), "GROQ_MODEL": os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b"),
        "OPENAI_API_KEY": os.environ.get("OPENAI_API_KEY", ""), "OPENAI_MODEL": os.environ.get("OPENAI_MODEL", "gpt-5.4-mini"),
        "SMTP_HOST": os.environ.get("SMTP_HOST", ""), "SMTP_PORT": int(os.environ.get("SMTP_PORT", "587")),
        "SMTP_SECURITY": os.environ.get("SMTP_SECURITY", "starttls"), "SMTP_USER": os.environ.get("SMTP_USER", ""),
        "SMTP_PASSWORD": os.environ.get("SMTP_PASSWORD", ""), "ALERT_FROM": os.environ.get("ALERT_FROM", ""),
        "ALERT_TO": os.environ.get("ALERT_TO", "")}
    settings.update(overrides or {})
    if settings["APP_ENV"] == "production":
        settings["SESSION_COOKIE_SECURE"] = True
    if settings["APP_ENV"] == "production" and len(settings["SECRET_KEY"]) < 32:
        raise RuntimeError("Produção exige SECRET_KEY aleatória com pelo menos 32 caracteres.")
    if settings["INTEGRATION_ONLY"] and not settings["INTEGRATION_ENABLED"]:
        raise RuntimeError("INTEGRATION_ONLY exige INTEGRATION_ENABLED.")
    if settings["INTEGRATION_ENABLED"] and len(settings["INTEGRATION_SHARED_KEY"]) < 32:
        raise RuntimeError("Integração exige chave compartilhada com pelo menos 32 caracteres.")
    Path(settings["DATA_DIR"]).mkdir(parents=True, exist_ok=True)
    Path(settings["PHOTO_DIR"]).mkdir(parents=True, exist_ok=True)
    if not settings["SECRET_KEY"]:
        keyfile = Path(settings["DATA_DIR"]) / "session.key"
        if not keyfile.exists():
            try:
                with keyfile.open("x", encoding="ascii") as output:
                    output.write(secrets.token_hex(48))
            except FileExistsError:
                pass
        settings["SECRET_KEY"] = keyfile.read_text(encoding="ascii").strip()
    settings["DUMMY_PASSWORD_HASH"] = generate_password_hash(secrets.token_urlsafe(32))
    app = Flask(__name__, static_folder=str(ROOT / "web"), static_url_path="/static")
    app.config.update(settings)
    init_db(app.config["DATABASE"])
    app.teardown_appcontext(close_db)

    @app.before_request
    def authorize():
        if request.path.startswith("/api/") and request.path not in ("/api/public-status", "/api/auth/login", "/api/auth/setup"):
            authenticate()
            require("read")

    @app.after_request
    def headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data: blob:; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'self'; base-uri 'none'; form-action 'self'"
        response.headers["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=()"
        response.headers["Cache-Control"] = "no-store" if not request.path.startswith("/static/") else "no-cache"
        return response

    @app.errorhandler(Problem)
    def problem(error):
        return jsonify(error=error.message), error.status

    @app.errorhandler(sqlite3.IntegrityError)
    def duplicate(error):
        return jsonify(error="Código, número de série ou nome já cadastrado; confira os dados."), 409

    @app.errorhandler(Exception)
    def unknown(error):
        if isinstance(error, HTTPException):
            return jsonify(error="Requisição inválida ou recurso não encontrado."), error.code
        app.logger.error("Falha de operação: %s", type(error).__name__)
        return jsonify(error="Não foi possível concluir a operação. Tente novamente."), 500

    @app.get("/")
    def home():
        return send_from_directory(ROOT / "web", "index.html")

    @app.get("/health")
    def health():
        db().execute("SELECT 1")
        return {"status": "ok"}

    @app.get("/api/public-status")
    def public_status():
        setup_allowed = app.config["APP_ENV"] == "development" and request.remote_addr in ("127.0.0.1", "::1") and not app.config["INTEGRATION_ONLY"]
        return {"setup_required": setup_allowed and not db().execute("SELECT 1 FROM users LIMIT 1").fetchone(), "csrf": csrf(), "integration_only": app.config["INTEGRATION_ONLY"]}

    @app.post("/api/auth/setup")
    def setup():
        validate_csrf()
        if app.config["APP_ENV"] != "development" or request.remote_addr not in ("127.0.0.1", "::1") or app.config["INTEGRATION_ONLY"]:
            raise Problem("Primeiro acesso disponível somente no computador local em desenvolvimento.", 403)
        data = body()
        with transaction():
            if db().execute("SELECT 1 FROM users LIMIT 1").fetchone():
                raise Problem("O administrador já foi configurado.", 409)
            create_user(data.get("username"), data.get("name"), data.get("password"))
        login(data)
        return {"message": "Administrador criado.", "csrf": csrf()}, 201

    @app.post("/api/auth/login")
    def sign_in():
        if app.config["INTEGRATION_ONLY"]:
            raise Problem("Entre pelo Casa Nova.", 403)
        login(body())
        return {"message": "Acesso autorizado.", "csrf": csrf()}

    @app.post("/api/auth/logout")
    def logout():
        token = session.get("sid", "")
        db().execute("DELETE FROM sessions WHERE token_hash=?", (hashlib.sha256(token.encode()).hexdigest(),))
        session.clear()
        return {"message": "Sessão encerrada."}

    @app.get("/api/session")
    def whoami():
        return {"user": g.actor, "csrf": csrf() if g.actor["source"] == "local" else None,
                "features": {"gallery": True, "vision": bool(app.config["GROQ_API_KEY"] or app.config["OPENAI_API_KEY"]), "illustration": bool(app.config["GROQ_API_KEY"] or app.config["OPENAI_API_KEY"]), "email": bool(app.config["SMTP_HOST"] and app.config["ALERT_FROM"] and app.config["ALERT_TO"]), "integration": app.config["INTEGRATION_ENABLED"]},
                "ticket_url": "/chamado_claude/ti?id_chamado=" if g.actor["source"] == "erp" else None}

    @app.get("/api/locations")
    def get_locations():
        return {"locations": domain.locations()}

    @app.post("/api/locations")
    @mutate("write")
    def add_location():
        data = body()
        name = domain.text(data, "name", 100, True)
        parent = domain.location(data["parent_id"]) if data.get("parent_id") is not None else None
        usable = data.get("usable", True)
        if not isinstance(usable, bool):
            raise Problem("Disponibilidade da localização inválida.")
        if usable and parent and not db().execute("SELECT usable FROM locations WHERE id=?", (parent,)).fetchone()[0]:
            usable = False
        location_id = db().execute("INSERT INTO locations(name,parent_id,usable,created_at) VALUES(?,?,?,?)", (name, parent, int(usable), now())).lastrowid
        audit("location_created", location_id, {"name": name, "usable": usable})
        return {"id": location_id, "message": "Localização cadastrada."}, 201

    @app.get("/api/items")
    def get_items():
        query, category = request.args.get("q", "")[:200], request.args.get("category", "")[:80]
        records = domain.item_rows(query, category, request.args.get("low") == "1")
        page = max(1, min(request.args.get("page", 1, type=int), 100000))
        return {"items": records[(page-1)*100:page*100], "total": len(records), "page": page, "pages": max(1, (len(records)+99)//100)}

    @app.get("/api/items/<int:item_id>")
    def item_detail(item_id):
        domain.item_or_404(item_id)
        item = next(row for row in domain.item_rows() if row["id"] == item_id)
        return {"item": item, "photo_ids": domain.gallery(item), "assets": [dict(row) for row in db().execute("SELECT * FROM assets WHERE item_id=? ORDER BY state,tag", (item_id,))],
                "balances": [dict(row) for row in db().execute("SELECT b.*,l.name,l.usable FROM balances b JOIN locations l ON l.id=b.location_id WHERE item_id=?", (item_id,))],
                "loans": [dict(row) for row in db().execute("SELECT * FROM loans WHERE item_id=? AND quantity>returned ORDER BY id DESC", (item_id,))], "movements": domain.movements(item_id, 40)}

    @app.post("/api/items")
    @mutate("write")
    def add_item():
        return domain.create_item(body())

    @app.patch("/api/items/<int:item_id>")
    @mutate("write")
    def patch_item(item_id):
        return domain.update_item(item_id, body())

    @app.post("/api/items/<int:item_id>/movements")
    @mutate("move")
    def move_item(item_id):
        return domain.move(item_id, body())

    @app.get("/api/movements")
    def get_movements():
        if request.args.get("view") == "pending":
            return {"deliveries": domain.pending_deliveries()}
        return {"movements": domain.movements(limit=300)}

    @app.get("/api/lookup")
    def lookup():
        code = request.args.get("code", "").strip()[:180]
        asset = db().execute("SELECT id,item_id FROM assets WHERE tag=? COLLATE NOCASE OR serial=? COLLATE NOCASE", (code, code)).fetchone()
        if asset:
            return {"item_id": asset["item_id"], "asset_id": asset["id"]}
        item = db().execute("SELECT id FROM items WHERE sku=?", (code,)).fetchone()
        if not item:
            raise Problem("Código não encontrado. Confira o patrimônio, série ou código do item.", 404)
        return {"item_id": item["id"]}

    @app.get("/api/alerts")
    def get_alerts():
        return {"alerts": [dict(row) for row in db().execute("SELECT a.*,i.name,i.sku,i.unit,i.minimum,i.target,MAX(0,i.target-a.available) replenish FROM alerts a JOIN items i ON i.id=a.item_id WHERE a.resolved_at IS NULL ORDER BY a.available,a.opened_at")],
                "email_pending": db().execute("SELECT COUNT(*) FROM deliveries WHERE status IN ('pending','failed')").fetchone()[0]}

    @app.post("/api/alerts/<int:alert_id>/acknowledge")
    @mutate("move")
    def acknowledge(alert_id):
        if not db().execute("UPDATE alerts SET acknowledged_by=?,acknowledged_at=? WHERE id=? AND resolved_at IS NULL", (g.actor["id"], now(), alert_id)).rowcount:
            raise Problem("Alerta não encontrado ou já resolvido.", 404)
        audit("alert_acknowledged", alert_id)
        return {"message": "Ciência registrada. O alerta será resolvido após a reposição."}

    @app.get("/api/summary")
    def summary():
        rows = domain.item_rows()
        return {"catalog_count": len(rows),
                "available_by_unit": {unit: sum(row["available"] for row in rows if row["unit"] == unit) for unit in set(row["unit"] for row in rows)},
                "assigned_by_unit": {unit: sum(row["assigned"] for row in rows if row["unit"] == unit) for unit in set(row["unit"] for row in rows)},
                "maintenance": sum(row["maintenance"] for row in rows),
                "available_items": sum(row["available"] > 0 for row in rows),
                "active_loans": db().execute("SELECT COUNT(*) FROM loans WHERE quantity>returned").fetchone()[0] + db().execute("SELECT COUNT(*) FROM assets WHERE state='in_use'").fetchone()[0],
                "low_count": sum(row["low"] for row in rows), "empty_count": sum(row["available"] == 0 for row in rows),
                "recent": domain.movements(limit=6), "categories": sorted(set(row["category"] for row in rows)),
                "overdue": db().execute("SELECT COUNT(*) FROM loans WHERE quantity>returned AND due_date<date('now','-3 hours')").fetchone()[0] + db().execute("SELECT COUNT(*) FROM assets WHERE state='in_use' AND due_date<date('now','-3 hours')").fetchone()[0]}

    @app.post("/api/photos")
    @mutate("write")
    def upload_photo():
        raw = body().get("data_url", "")
        if not isinstance(raw, str) or not raw.startswith(("data:image/jpeg;base64,", "data:image/png;base64,", "data:image/webp;base64,")) or len(raw) > 11_200_000:
            raise Problem("Envie uma imagem JPEG, PNG ou WebP de até 8 MB.")
        try:
            payload = base64.b64decode(raw.split(",", 1)[1], validate=True)
            if len(payload) > 8 * 1024 * 1024:
                raise ValueError()
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(payload)) as original:
                    if original.width * original.height > 20_000_000 or original.format not in ("JPEG", "PNG", "WEBP"):
                        raise ValueError()
                    image = ImageOps.exif_transpose(original).convert("RGB")
                    image.thumbnail((2400, 2400))
                    clean = io.BytesIO()
                    image.save(clean, format="JPEG", quality=90)
        except (ValueError, OSError, UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning):
            raise Problem("Imagem inválida, muito grande ou não suportada.")
        photo_id = uuid.uuid4().hex
        filename = photo_id + ".jpg"
        (Path(app.config["PHOTO_DIR"]) / filename).write_bytes(clean.getvalue())
        db().execute("INSERT INTO photos VALUES(?,?,?,?)", (photo_id, filename, g.actor["id"], now()))
        audit("photo_uploaded", photo_id)
        return {"id": photo_id}, 201

    @app.get("/api/photos/<photo_id>")
    def get_photo(photo_id):
        row = db().execute("SELECT filename FROM photos WHERE id=?", (photo_id,)).fetchone()
        if not row:
            raise Problem("Foto não encontrada.", 404)
        return send_from_directory(app.config["PHOTO_DIR"], row["filename"], mimetype="image/jpeg")

    @app.post("/api/photos/<photo_id>/illustrate")
    def illustrate_photo(photo_id):
        require("write")
        return illustration.generate(photo_id, (request.get_json(silent=True) or {}).get("previous_cover"))

    @app.post("/api/photos/<photo_id>/analyze")
    def analyze_photo(photo_id):
        require("write")
        return vision.analyze(photo_id)

    @app.get("/api/items/<int:item_id>/qr")
    def qr(item_id):
        domain.item_or_404(item_id)
        import qrcode
        asset_id = request.args.get("asset_id", type=int)
        if asset_id and not db().execute("SELECT 1 FROM assets WHERE id=? AND item_id=?", (asset_id, item_id)).fetchone():
            raise Problem("Equipamento não encontrado.", 404)
        url = app.config["ERP_PUBLIC_URL"] if g.actor["source"] == "erp" else app.config["PUBLIC_URL"]
        url += ("&" if "?" in url else "?") + "item=" + str(item_id)
        if asset_id:
            url += "&asset=" + str(asset_id)
        output = io.BytesIO()
        qrcode.make(url).save(output, format="PNG")
        output.seek(0)
        return send_file(output, mimetype="image/png")

    @app.get("/api/export")
    def export():
        output = io.StringIO(newline="")
        output.write("\ufeff")
        writer = csv.writer(output, delimiter=";")
        writer.writerow(["Código", "Nome", "Categoria", "Fabricante", "Modelo", "Controle", "Disponível", "Em uso", "Em manutenção", "Mínimo", "Meta"])
        for item in domain.item_rows():
            values = [item[key] for key in ("sku", "name", "category", "manufacturer", "model", "mode", "available", "assigned", "maintenance", "minimum", "target")]
            writer.writerow(["'" + value if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")) else value for value in values])
        return Response(output.getvalue(), mimetype="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="inventario-ti.csv"'})

    @app.get("/api/users")
    def get_users():
        require("admin")
        return {"users": [dict(row) for row in db().execute("SELECT id,username,name,role,active FROM users ORDER BY name")]}

    @app.post("/api/users")
    @mutate("admin")
    def add_user():
        data = body()
        user_id = create_user(data.get("username"), data.get("name"), data.get("password"), data.get("role", "viewer"))
        audit("user_created", user_id, {"role": data.get("role", "viewer")})
        return {"id": user_id, "message": "Usuário criado."}, 201

    @app.patch("/api/users/<int:user_id>")
    @mutate("admin")
    def change_user(user_id):
        data = body()
        current = db().execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        if not current:
            raise Problem("Usuário não encontrado.", 404)
        active = data.get("active", bool(current["active"]))
        role = data.get("role", current["role"])
        if not isinstance(active, bool) or role not in ("admin", "operator", "viewer"):
            raise Problem("Perfil ou situação inválidos.")
        if current["role"] == "admin" and current["active"] and (not active or role != "admin") and db().execute("SELECT COUNT(*) FROM users WHERE role='admin' AND active=1").fetchone()[0] <= 1:
            raise Problem("Mantenha pelo menos um administrador ativo.", 409)
        db().execute("UPDATE users SET active=?,role=? WHERE id=?", (int(active), role, user_id))
        db().execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
        audit("user_changed", user_id, {"role": role, "active": active})
        return {"message": "Usuário atualizado; sessões anteriores revogadas."}

    return app
