import argparse
import getpass
import json
import sqlite3
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent / ".env")
from inventory.app import create_app
from inventory.db import obter_banco, transacao
from inventory.security import criar_usuario
from inventory.notifications import processar_alertas_pendentes
from werkzeug.security import generate_password_hash


def main():
    """Executa comandos administrativos locais para o inventário."""
    analisador = argparse.ArgumentParser(description="Operação local do inventário de TI")
    comandos = analisador.add_subparsers(dest="comando", required=True)
    comandos.add_parser("create-admin", help="Cria administrador com senha digitada de forma oculta")
    comandos.add_parser("reset-password", help="Altera senha de conta local e revoga sessões")
    comandos.add_parser("notify", help="Processa até 100 alertas de e-mail pendentes")
    comando_backup = comandos.add_parser("backup", help="Cópia consistente do banco; copie fotos e chaves separadamente")
    comando_backup.add_argument("destino", type=Path)
    argumentos = analisador.parse_args()
    aplicacao = create_app()
    with aplicacao.app_context():
        if argumentos.comando in ("create-admin", "reset-password"):
            nome_de_usuario = input("Usuário: ").strip()
            nome = input("Nome: ").strip() if argumentos.comando == "create-admin" else ""
            senha = getpass.getpass("Senha (mínimo 12 caracteres): ")
            if senha != getpass.getpass("Confirme a senha: "):
                raise SystemExit("As senhas não coincidem.")
            with transacao():
                if argumentos.comando == "create-admin":
                    criar_usuario(nome_de_usuario, nome, senha)
                else:
                    if not 12 <= len(senha) <= 200:
                        raise SystemExit("Senha fora do limite de 12 a 200 caracteres.")
                    usuario = obter_banco().execute("SELECT id FROM users WHERE username=?", (nome_de_usuario,)).fetchone()
                    if not usuario:
                        raise SystemExit("Usuário não encontrado.")
                    obter_banco().execute("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(senha), usuario["id"]))
                    obter_banco().execute("DELETE FROM sessions WHERE user_id=?", (usuario["id"],))
            print("Conta atualizada.")
        elif argumentos.comando == "notify":
            print(json.dumps(processar_alertas_pendentes(aplicacao.config), ensure_ascii=False))
        elif argumentos.comando == "backup":
            destino = argumentos.destino.resolve()
            if destino.exists() or destino == Path(aplicacao.config["DATABASE"]).resolve():
                raise SystemExit("Escolha um destino novo para preservar as cópias existentes.")
            destino.parent.mkdir(parents=True, exist_ok=True)
            with sqlite3.connect(destino) as banco_de_destino:
                obter_banco().backup(banco_de_destino)
                if banco_de_destino.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise SystemExit("Verificação do backup falhou.")
            print(f"Backup consistente verificado: {destino}")


if __name__ == "__main__":
    main()
