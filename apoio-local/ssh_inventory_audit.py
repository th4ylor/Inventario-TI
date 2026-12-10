"""Ponte de inspeção SSH usada pelos utilitários locais de auditoria.

As credenciais são solicitadas sem exibição e usadas somente para abrir a conexão.
O protocolo de entrada e saída permanece em JSON para continuar compatível com o
programa que controla esta ponte.
"""

import getpass
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "ssh-audit-deps"))
import paramiko


sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ARQUIVO_DE_REGISTROS = Path(__file__).parent / "inventory-audit" / "records.jsonl"
ARQUIVO_DE_REGISTROS.parent.mkdir(parents=True, exist_ok=True)

COMANDOS_NEGADOS = re.compile(
    r"\b(rm|mv|cp|touch|mkdir|chmod|chown|tee|sed\s+-i|npm|npx|php|artisan|"
    r"pip|systemctl|service|mysql|psql|sqlite3|curl|wget)\b|[>]"
)


def emitir_resultado(valor):
    """Envia uma resposta JSON e registra localmente saídas identificadas."""
    if "id" in valor:
        with ARQUIVO_DE_REGISTROS.open("a", encoding="utf-8") as arquivo_de_registro:
            arquivo_de_registro.write(json.dumps(valor, ensure_ascii=False) + "\n")

        # A resposta resumida evita repetir no processo controlador a saída já salva.
        resumo = {
            "id": valor.get("id"),
            "saved_locally": True,
            "error": valor.get("error"),
            "exit": valor.get("exit"),
        }
        print(json.dumps(resumo), flush=True)
        return

    print(json.dumps(valor, ensure_ascii=False), flush=True)


def ocultar_segredos(texto):
    """Remove credenciais comuns antes que uma saída seja exibida ou registrada."""
    padroes_de_linha_sensivel = (
        r"(?im)^.*(?:senha|password|passwd|secret|api[_-]?key|access[_-]?token|"
        r"private[_-]?key).*$",
        r"(?im)^.*PHP_AUTH_PW.*=[^=].*['\"][^'\"]+['\"].*$",
    )
    for padrao in padroes_de_linha_sensivel:
        texto = re.sub(padrao, "[Sensitive configuration line omitted]", texto)

    texto = re.sub(r"(?i)(://[^\s:/]+:)[^\s@]+(@)", r"\1[REDACTED]\2", texto)
    return re.sub(
        r"(?i)(\b(?:password|passwd|secret|api[_-]?key|access[_-]?token|"
        r"private[_-]?key)\b\s*[=:]\s*)('([^']*)'|\"([^\"]*)\")",
        r"\1'[REDACTED]'",
        texto,
    )


def executar_inspecao():
    """Mantém a sessão SSH somente leitura até receber a ordem de encerramento."""
    emitir_resultado({"status": "awaiting_password_hidden_input"})
    senha = getpass.getpass("Senha SSH (entrada oculta): ")

    cliente_ssh = paramiko.SSHClient()
    arquivo_de_hosts_confiaveis = Path.home() / ".ssh" / "known_hosts"
    cliente_ssh.load_system_host_keys(str(arquivo_de_hosts_confiaveis))
    cliente_ssh.set_missing_host_key_policy(paramiko.RejectPolicy())

    try:
        cliente_ssh.connect(
            "100.100.0.20",
            username="root",
            password=senha,
            allow_agent=False,
            look_for_keys=False,
            timeout=15,
            auth_timeout=20,
        )
        del senha

        canal_sftp = cliente_ssh.open_sftp()
        emitir_resultado({"status": "connected", "mode": "read_only_inspection"})

        for linha_de_entrada in sys.stdin:
            requisicao = None
            try:
                requisicao = json.loads(linha_de_entrada)
                acao = requisicao.get("action")

                if acao == "close":
                    break

                if acao == "exec":
                    executar_comando(cliente_ssh, requisicao)
                elif acao in ("list", "read"):
                    acessar_arquivo(canal_sftp, requisicao, acao)
                else:
                    raise ValueError("A ação de inspeção informada não é reconhecida.")
            except Exception as erro:
                identificador = requisicao.get("id") if isinstance(requisicao, dict) else None
                emitir_resultado(
                    {
                        "id": identificador,
                        "error": type(erro).__name__ + ": " + str(erro),
                    }
                )
    finally:
        cliente_ssh.close()


def executar_comando(cliente_ssh, requisicao):
    """Executa comandos de consulta e devolve suas saídas sem segredos conhecidos."""
    comando = requisicao["command"]
    if COMANDOS_NEGADOS.search(comando):
        raise ValueError("O comando informado não é permitido durante a inspeção.")

    _, saida_padrao, saida_de_erro = cliente_ssh.exec_command(comando, timeout=30)
    texto_de_saida = saida_padrao.read(150000).decode("utf-8", "replace")
    texto_de_erro = saida_de_erro.read(10000).decode("utf-8", "replace")
    codigo_de_saida = saida_padrao.channel.recv_exit_status()
    emitir_resultado(
        {
            "id": requisicao.get("id"),
            "stdout": ocultar_segredos(texto_de_saida),
            "stderr": ocultar_segredos(texto_de_erro),
            "exit": codigo_de_saida,
        }
    )


def acessar_arquivo(canal_sftp, requisicao, acao):
    """Lista uma pasta ou lê um trecho de arquivo dentro da aplicação remota."""
    caminho = requisicao["path"]
    if not caminho.startswith("/mnt/ct101-var/") or "/../" in caminho:
        raise ValueError("O caminho está fora da área autorizada para inspeção.")

    caminho_sensivel = Path(caminho).name.startswith(".env") or any(
        trecho in caminho for trecho in ("/.git/", "/private/", "/.ssh/")
    )
    if caminho_sensivel:
        raise ValueError("O caminho solicitado contém dados sensíveis.")

    if acao == "list":
        entradas = [
            {"name": item.filename, "size": item.st_size, "mode": item.st_mode}
            for item in canal_sftp.listdir_attr(caminho)
        ]
        emitir_resultado(
            {"id": requisicao.get("id"), "path": caminho, "entries": entradas}
        )
        return

    with canal_sftp.open(caminho, "r") as arquivo_remoto:
        limite_de_bytes = requisicao.get("max_bytes", 100000)
        conteudo = arquivo_remoto.read(limite_de_bytes).decode("utf-8", "replace")

    linhas = conteudo.splitlines()
    primeira_linha = requisicao.get("start", 1)
    ultima_linha = requisicao.get("end", len(linhas))
    trecho = "\n".join(
        f"{numero}: {linha}"
        for numero, linha in enumerate(linhas, start=1)
        if primeira_linha <= numero <= ultima_linha
    )
    emitir_resultado(
        {"id": requisicao.get("id"), "path": caminho, "text": ocultar_segredos(trecho)}
    )


if __name__ == "__main__":
    executar_inspecao()
