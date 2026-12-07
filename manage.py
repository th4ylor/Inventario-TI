import argparse
import getpass
import json
import secrets
import sqlite3
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent / ".env")
from inventory.app import create_app
from inventory.db import db, transaction
from inventory.security import create_user
from inventory.notifications import notify_pending
from werkzeug.security import generate_password_hash


def main():
    parser = argparse.ArgumentParser(description="Operação local do inventário de TI")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("create-admin", help="Cria administrador com senha digitada de forma oculta")
    sub.add_parser("reset-password", help="Altera senha de conta local e revoga sessões")
    sub.add_parser("notify", help="Processa até 100 alertas de e-mail pendentes")
    backup = sub.add_parser("backup", help="Cópia consistente do banco; copie fotos e chaves separadamente")
    backup.add_argument("destination", type=Path)
    args = parser.parse_args()
    app = create_app()
    with app.app_context():
        if args.command in ("create-admin", "reset-password"):
            username = input("Usuário: ").strip()
            name = input("Nome: ").strip() if args.command == "create-admin" else ""
            password = getpass.getpass("Senha (mínimo 12 caracteres): ")
            if password != getpass.getpass("Confirme a senha: "):
                raise SystemExit("As senhas não coincidem.")
            with transaction():
                if args.command == "create-admin":
                    create_user(username, name, password)
                else:
                    if not 12 <= len(password) <= 200:
                        raise SystemExit("Senha fora do limite de 12 a 200 caracteres.")
                    user = db().execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
                    if not user:
                        raise SystemExit("Usuário não encontrado.")
                    db().execute("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(password), user["id"]))
                    db().execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))
            print("Conta atualizada.")
        elif args.command == "notify":
            print(json.dumps(notify_pending(app.config), ensure_ascii=False))
        elif args.command == "backup":
            target = args.destination.resolve()
            if target.exists() or target == Path(app.config["DATABASE"]).resolve():
                raise SystemExit("Escolha um destino novo para preservar as cópias existentes.")
            target.parent.mkdir(parents=True, exist_ok=True)
            with sqlite3.connect(target) as destination:
                db().backup(destination)
                if destination.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise SystemExit("Verificação do backup falhou.")
            print(f"Backup consistente verificado: {target}")


if __name__ == "__main__":
    main()
