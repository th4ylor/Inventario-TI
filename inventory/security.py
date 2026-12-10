import base64
import hashlib
import hmac
import json
import re
import secrets
import time
from functools import wraps
from flask import current_app, g, jsonify, request, session
from werkzeug.security import generate_password_hash, check_password_hash
from .db import obter_banco, agora_utc, transacao

PERMISSOES_POR_PERFIL = {
    "admin": ["read", "write", "move", "admin"],
    "operator": ["read", "write", "move"],
    "viewer": ["read"],
}


class ErroDaAplicacao(Exception):
    """Erro esperado da aplicação, com mensagem e código HTTP para a rota."""

    def __init__(self, mensagem, codigo_http=400):
        self.mensagem = mensagem
        self.codigo_http = codigo_http


def ler_corpo_json():
    """Lê o corpo da requisição e exige um objeto JSON."""
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict):
        raise ErroDaAplicacao("Envie um objeto JSON válido.")
    return dados


def obter_token_csrf():
    """Cria ou recupera o token CSRF da sessão atual."""
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def validar_token_csrf():
    """Confere se a requisição apresentou o token CSRF da sessão."""
    if not hmac.compare_digest(request.headers.get("X-CSRF-Token", ""), obter_token_csrf()):
        raise ErroDaAplicacao("Sessão de segurança expirada. Atualize a página.", 403)


def autenticar_usuario():
    """Autentica uma sessão local ou uma requisição assinada pelo ERP."""
    if request.headers.get("X-Inventory-Signature"):
        return autenticar_integracao()
    if current_app.config["INTEGRATION_ONLY"]:
        raise ErroDaAplicacao("Acesso disponível pelo Casa Nova.", 401)
    token_da_sessao = session.get("sid", "")
    usuario = obter_banco().execute(
        """
        SELECT u.*
        FROM sessions s
        JOIN users u ON u.id = s.user_id
        WHERE s.token_hash = ? AND s.expires_at > ? AND u.active = 1
        """,
        (hashlib.sha256(token_da_sessao.encode()).hexdigest(), int(time.time())),
    ).fetchone()
    if not usuario:
        raise ErroDaAplicacao("Entre para acessar o inventário.", 401)
    g.actor = {
        "id": f"local:{usuario['id']}",
        "name": usuario["name"],
        "scopes": PERMISSOES_POR_PERFIL[usuario["role"]],
        "role": usuario["role"],
        "user_id": usuario["id"],
        "source": "local",
    }
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        validar_token_csrf()


def autenticar_integracao():
    """Valida assinatura, validade temporal, identidade e nonce do ERP."""
    chave_compartilhada = current_app.config["INTEGRATION_SHARED_KEY"]
    if not current_app.config["INTEGRATION_ENABLED"] or len(chave_compartilhada) < 32:
        raise ErroDaAplicacao("Integração não habilitada.", 403)
    instante = request.headers.get("X-Inventory-Time", "")
    nonce = request.headers.get("X-Inventory-Nonce", "")
    identidade = request.headers.get("X-Inventory-Identity", "")
    requisicao_expirada = not instante.isdigit() or abs(int(time.time()) - int(instante)) > 60
    nonce_invalido = not re.fullmatch(r"[a-f0-9]{32}", nonce)
    if requisicao_expirada or nonce_invalido or len(identidade) > 2048:
        raise ErroDaAplicacao("Assinatura de integração inválida ou expirada.", 403)
    consulta = request.query_string.decode("ascii")
    recurso = request.path + ("?" + consulta if consulta else "")
    hash_do_corpo = hashlib.sha256(request.get_data()).hexdigest()
    conteudo_assinado = "\n".join(
        (request.method, recurso, instante, nonce, identidade, hash_do_corpo)
    )
    assinatura_esperada = hmac.new(
        chave_compartilhada.encode(), conteudo_assinado.encode(), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(assinatura_esperada, request.headers.get("X-Inventory-Signature", "")):
        raise ErroDaAplicacao("Assinatura de integração inválida.", 403)
    try:
        identidade_usuario = json.loads(
            base64.urlsafe_b64decode(identidade + "=" * (-len(identidade) % 4))
        )
        id_de_usuario_valido = re.fullmatch(r"erp:[1-9][0-9]*", identidade_usuario["id"])
        permissoes_validas = isinstance(identidade_usuario["scopes"], list) and set(
            identidade_usuario["scopes"]
        ).issubset(PERMISSOES_POR_PERFIL["admin"])
        if not id_de_usuario_valido or not permissoes_validas:
            raise ValueError()
        if not isinstance(identidade_usuario["name"], str) or not 1 <= len(identidade_usuario["name"]) <= 160:
            raise ValueError()
    except (KeyError, ValueError, TypeError):
        raise ErroDaAplicacao("Identidade de integração inválida.", 403)
    with transacao():
        obter_banco().execute("DELETE FROM nonces WHERE expires_at<?", (int(time.time()),))
        try:
            obter_banco().execute("INSERT INTO nonces VALUES(?,?)", (nonce, int(time.time()) + 120))
        except Exception:
            raise ErroDaAplicacao("Requisição de integração já utilizada.", 409)
    g.actor = {**identidade_usuario, "role": "Casa Nova", "source": "erp"}


def exigir_permissao(escopo):
    """Interrompe a operação se o usuário não possuir a permissão pedida."""
    if escopo not in g.actor["scopes"]:
        raise ErroDaAplicacao("Você não tem permissão para esta ação.", 403)


def proteger_mutacao(escopo):
    """Autoriza mudanças e salva resposta e dados na mesma transação."""
    def decorar(funcao):
        @wraps(funcao)
        def executar(*argumentos, **argumentos_nomeados):
            exigir_permissao(escopo)
            chave_de_repeticao = request.headers.get("Idempotency-Key", "")
            if not re.fullmatch(r"[A-Za-z0-9_-]{12,100}", chave_de_repeticao):
                raise ErroDaAplicacao("Identificador da operação ausente ou inválido.")
            identificacao_da_solicitacao = request.method + request.full_path
            impressao_digital = hashlib.sha256(
                identificacao_da_solicitacao.encode() + request.get_data()
            ).hexdigest()
            with transacao():
                registro_de_repeticao = obter_banco().execute("SELECT * FROM requests WHERE actor=? AND key=?", (g.actor["id"], chave_de_repeticao)).fetchone()
                if registro_de_repeticao:
                    if registro_de_repeticao["fingerprint"] != impressao_digital:
                        raise ErroDaAplicacao("Identificador já usado para outra operação.", 409)
                    return jsonify(json.loads(registro_de_repeticao["response"])), registro_de_repeticao["status"]
                retorno = funcao(*argumentos, **argumentos_nomeados)
                resposta, codigo_http = retorno if isinstance(retorno, tuple) else (retorno, 200)
                obter_banco().execute("INSERT INTO requests VALUES(?,?,?,?,?,?)", (g.actor["id"], chave_de_repeticao, impressao_digital, codigo_http, json.dumps(resposta, ensure_ascii=False), agora_utc()))
            return jsonify(resposta), codigo_http
        return executar
    return decorar


def registrar_auditoria(acao, objeto, detalhes=None):
    """Registra a ação executada pelo usuário na trilha de auditoria."""
    obter_banco().execute("INSERT INTO audit(actor,action,subject,details,created_at) VALUES(?,?,?,?,?)",
                 (g.actor["id"], acao, str(objeto), json.dumps(detalhes or {}, ensure_ascii=False), agora_utc()))


def criar_usuario(nome_de_usuario, nome, senha, perfil="admin"):
    """Valida os dados e cria uma conta local com senha protegida."""
    if not re.fullmatch(r"[a-zA-Z0-9_.@-]{3,80}", nome_de_usuario or ""):
        raise ErroDaAplicacao("Usuário deve ter de 3 a 80 caracteres, sem espaços.")
    if not isinstance(senha, str) or not 12 <= len(senha) <= 200:
        raise ErroDaAplicacao("A senha deve ter de 12 a 200 caracteres.")
    if perfil not in PERMISSOES_POR_PERFIL or not isinstance(nome, str) or not 2 <= len(nome.strip()) <= 120:
        raise ErroDaAplicacao("Nome ou perfil inválido.")
    return obter_banco().execute("INSERT INTO users(username,name,password_hash,role,created_at) VALUES(?,?,?,?,?)",
                        (nome_de_usuario, nome.strip(), generate_password_hash(senha), perfil, agora_utc())).lastrowid


def iniciar_sessao(dados):
    """Confere credenciais, limita tentativas e abre uma sessão local."""
    validar_token_csrf()
    nome_de_usuario = dados.get("username", "")
    senha = dados.get("password", "")
    if not isinstance(nome_de_usuario, str) or not isinstance(senha, str) or len(nome_de_usuario) > 80 or len(senha) > 200:
        raise ErroDaAplicacao("Credenciais inválidas.", 401)
    chaves_de_limite = [
        hashlib.sha256(
            f"login:{request.remote_addr}:{nome_de_usuario.casefold()}".encode()
        ).hexdigest(),
        hashlib.sha256(f"ip:{request.remote_addr}".encode()).hexdigest(),
    ]
    instante_atual = int(time.time())
    with transacao():
        for chave_de_limite, limite_de_tentativas in zip(chaves_de_limite, (10, 50)):
            registro_de_limite = obter_banco().execute("SELECT * FROM login_limits WHERE key=?", (chave_de_limite,)).fetchone()
            if registro_de_limite and registro_de_limite["reset_at"] > instante_atual and registro_de_limite["attempts"] >= limite_de_tentativas:
                raise ErroDaAplicacao("Muitas tentativas. Aguarde até 15 minutos.", 429)
            obter_banco().execute("INSERT INTO login_limits VALUES(?,1,?) ON CONFLICT(key) DO UPDATE SET attempts=CASE WHEN reset_at<=? THEN 1 ELSE attempts+1 END,reset_at=CASE WHEN reset_at<=? THEN ? ELSE reset_at END",
                         (chave_de_limite, instante_atual + 900, instante_atual, instante_atual, instante_atual + 900))
    usuario = obter_banco().execute("SELECT * FROM users WHERE username=? AND active=1", (nome_de_usuario,)).fetchone()
    senha_valida = check_password_hash(usuario["password_hash"] if usuario else current_app.config["DUMMY_PASSWORD_HASH"], senha)
    if not usuario or not senha_valida:
        raise ErroDaAplicacao("Usuário ou senha inválidos.", 401)
    token_sessao = secrets.token_urlsafe(40)
    with transacao():
        obter_banco().execute("DELETE FROM sessions WHERE expires_at<=?", (instante_atual,))
        obter_banco().execute("INSERT INTO sessions VALUES(?,?,?)", (hashlib.sha256(token_sessao.encode()).hexdigest(), usuario["id"], instante_atual + 43200))
        obter_banco().execute("DELETE FROM login_limits WHERE key=?", (chaves_de_limite[0],))
    session.clear()
    session["sid"] = token_sessao
    obter_token_csrf()
