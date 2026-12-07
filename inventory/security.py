import base64
import hashlib
import hmac
import json
import re
import secrets
import time
from functools import wraps
from flask import current_app, g, request, session, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from .db import db, now, transaction

ROLES = {"admin": ["read", "write", "move", "admin"], "operator": ["read", "write", "move"], "viewer": ["read"]}


class Problem(Exception):
    def __init__(self, message, status=400):
        self.message, self.status = message, status


def body():
    value = request.get_json(silent=True)
    if not isinstance(value, dict):
        raise Problem("Envie um objeto JSON válido.")
    return value


def csrf():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def validate_csrf():
    if not hmac.compare_digest(request.headers.get("X-CSRF-Token", ""), csrf()):
        raise Problem("Sessão de segurança expirada. Atualize a página.", 403)


def authenticate():
    if request.headers.get("X-Inventory-Signature"):
        return authenticate_integration()
    if current_app.config["INTEGRATION_ONLY"]:
        raise Problem("Acesso disponível pelo Casa Nova.", 401)
    token = session.get("sid", "")
    row = db().execute("SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires_at>? AND u.active=1",
                       (hashlib.sha256(token.encode()).hexdigest(), int(time.time()))).fetchone()
    if not row:
        raise Problem("Entre para acessar o inventário.", 401)
    g.actor = {"id": f"local:{row['id']}", "name": row["name"], "scopes": ROLES[row["role"]], "role": row["role"], "user_id": row["id"], "source": "local"}
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        validate_csrf()


def authenticate_integration():
    secret = current_app.config["INTEGRATION_SHARED_KEY"]
    if not current_app.config["INTEGRATION_ENABLED"] or len(secret) < 32:
        raise Problem("Integração não habilitada.", 403)
    timestamp = request.headers.get("X-Inventory-Time", "")
    nonce = request.headers.get("X-Inventory-Nonce", "")
    identity = request.headers.get("X-Inventory-Identity", "")
    if not timestamp.isdigit() or abs(int(time.time()) - int(timestamp)) > 60 or not re.fullmatch(r"[a-f0-9]{32}", nonce) or len(identity) > 2048:
        raise Problem("Assinatura de integração inválida ou expirada.", 403)
    target = request.path + ("?" + request.query_string.decode("ascii") if request.query_string else "")
    canonical = "\n".join((request.method, target, timestamp, nonce, identity, hashlib.sha256(request.get_data()).hexdigest()))
    expected = hmac.new(secret.encode(), canonical.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, request.headers.get("X-Inventory-Signature", "")):
        raise Problem("Assinatura de integração inválida.", 403)
    try:
        actor = json.loads(base64.urlsafe_b64decode(identity + "=" * (-len(identity) % 4)))
        if not re.fullmatch(r"erp:[1-9][0-9]*", actor["id"]) or not isinstance(actor["scopes"], list) or not set(actor["scopes"]).issubset(set(ROLES["admin"])):
            raise ValueError()
        if not isinstance(actor["name"], str) or not 1 <= len(actor["name"]) <= 160:
            raise ValueError()
    except (KeyError, ValueError, TypeError):
        raise Problem("Identidade de integração inválida.", 403)
    with transaction():
        db().execute("DELETE FROM nonces WHERE expires_at<?", (int(time.time()),))
        try:
            db().execute("INSERT INTO nonces VALUES(?,?)", (nonce, int(time.time()) + 120))
        except Exception:
            raise Problem("Requisição de integração já utilizada.", 409)
    g.actor = {**actor, "role": "Casa Nova", "source": "erp"}


def require(scope):
    if scope not in g.actor["scopes"]:
        raise Problem("Você não tem permissão para esta ação.", 403)


def mutate(scope):
    """Serialize stock operations; commit data and the retry receipt together."""
    def decorate(function):
        @wraps(function)
        def wrapped(*args, **kwargs):
            require(scope)
            key = request.headers.get("Idempotency-Key", "")
            if not re.fullmatch(r"[A-Za-z0-9_-]{12,100}", key):
                raise Problem("Identificador da operação ausente ou inválido.")
            fingerprint = hashlib.sha256((request.method + request.full_path).encode() + request.get_data()).hexdigest()
            with transaction():
                receipt = db().execute("SELECT * FROM requests WHERE actor=? AND key=?", (g.actor["id"], key)).fetchone()
                if receipt:
                    if receipt["fingerprint"] != fingerprint:
                        raise Problem("Identificador já usado para outra operação.", 409)
                    return jsonify(json.loads(receipt["response"])), receipt["status"]
                value = function(*args, **kwargs)
                payload, status = value if isinstance(value, tuple) else (value, 200)
                db().execute("INSERT INTO requests VALUES(?,?,?,?,?,?)", (g.actor["id"], key, fingerprint, status, json.dumps(payload, ensure_ascii=False), now()))
            return jsonify(payload), status
        return wrapped
    return decorate


def audit(action, subject, details=None):
    db().execute("INSERT INTO audit(actor,action,subject,details,created_at) VALUES(?,?,?,?,?)",
                 (g.actor["id"], action, str(subject), json.dumps(details or {}, ensure_ascii=False), now()))


def create_user(username, name, password, role="admin"):
    if not re.fullmatch(r"[a-zA-Z0-9_.@-]{3,80}", username or ""):
        raise Problem("Usuário deve ter de 3 a 80 caracteres, sem espaços.")
    if not isinstance(password, str) or not 12 <= len(password) <= 200:
        raise Problem("A senha deve ter de 12 a 200 caracteres.")
    if role not in ROLES or not isinstance(name, str) or not 2 <= len(name.strip()) <= 120:
        raise Problem("Nome ou perfil inválido.")
    return db().execute("INSERT INTO users(username,name,password_hash,role,created_at) VALUES(?,?,?,?,?)",
                        (username, name.strip(), generate_password_hash(password), role, now())).lastrowid


def login(data):
    validate_csrf()
    username, password = data.get("username", ""), data.get("password", "")
    if not isinstance(username, str) or not isinstance(password, str) or len(username) > 80 or len(password) > 200:
        raise Problem("Credenciais inválidas.", 401)
    limit_keys = [hashlib.sha256(f"login:{request.remote_addr}:{username.casefold()}".encode()).hexdigest(), hashlib.sha256(f"ip:{request.remote_addr}".encode()).hexdigest()]
    current = int(time.time())
    with transaction():
        for key, threshold in zip(limit_keys, (10, 50)):
            limit = db().execute("SELECT * FROM login_limits WHERE key=?", (key,)).fetchone()
            if limit and limit["reset_at"] > current and limit["attempts"] >= threshold:
                raise Problem("Muitas tentativas. Aguarde até 15 minutos.", 429)
            db().execute("INSERT INTO login_limits VALUES(?,1,?) ON CONFLICT(key) DO UPDATE SET attempts=CASE WHEN reset_at<=? THEN 1 ELSE attempts+1 END,reset_at=CASE WHEN reset_at<=? THEN ? ELSE reset_at END",
                         (key, current + 900, current, current, current + 900))
    user = db().execute("SELECT * FROM users WHERE username=? AND active=1", (username,)).fetchone()
    password_ok = check_password_hash(user["password_hash"] if user else current_app.config["DUMMY_PASSWORD_HASH"], password)
    if not user or not password_ok:
        raise Problem("Usuário ou senha inválidos.", 401)
    token = secrets.token_urlsafe(40)
    with transaction():
        db().execute("DELETE FROM sessions WHERE expires_at<=?", (current,))
        db().execute("INSERT INTO sessions VALUES(?,?,?)", (hashlib.sha256(token.encode()).hexdigest(), user["id"], current + 43200))
        db().execute("DELETE FROM login_limits WHERE key=?", (limit_keys[0],))
    session.clear()
    session["sid"] = token
    csrf()
