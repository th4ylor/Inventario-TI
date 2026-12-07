"""Local SSH inspection bridge. Credentials arrive on stdin and are never saved."""
import json
import getpass
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "ssh-audit-deps"))
import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = "/mnt/ct101-var/www/app"
OUTPUT = Path(__file__).parent / "inventory-audit" / "records.jsonl"
OUTPUT.parent.mkdir(parents=True, exist_ok=True)

def emit(value):
    if "id" in value:
        with OUTPUT.open("a", encoding="utf-8") as out:
            out.write(json.dumps(value, ensure_ascii=False) + "\n")
        print(json.dumps({"id": value.get("id"), "saved_locally": True,
                          "error": value.get("error"), "exit": value.get("exit")}), flush=True)
    else:
        print(json.dumps(value, ensure_ascii=False), flush=True)

def redact(text):
    text = re.sub(r"(?im)^.*(?:senha|password|passwd|secret|api[_-]?key|access[_-]?token|private[_-]?key).*$", "[Sensitive configuration line omitted]", text)
    text = re.sub(r"(?im)^.*PHP_AUTH_PW.*=[^=].*['\"][^'\"]+['\"].*$", "[Sensitive configuration line omitted]", text)
    text = re.sub(r"(?i)(://[^\s:/]+:)[^\s@]+(@)", r"\1[REDACTED]\2", text)
    text = re.sub(r"(?i)(\b(?:password|passwd|secret|api[_-]?key|access[_-]?token|private[_-]?key)\b\s*[=:]\s*)('([^']*)'|\"([^\"]*)\")", r"\1'[REDACTED]'", text)
    return text

emit({"status": "awaiting_password_hidden_input"})
auth = {"password": getpass.getpass("SSH password (hidden): ")}
client = paramiko.SSHClient()
client.load_system_host_keys(str(Path.home() / ".ssh" / "known_hosts"))
client.set_missing_host_key_policy(paramiko.RejectPolicy())
try:
    client.connect("100.100.0.20", username="root", password=auth.pop("password"),
                   allow_agent=False, look_for_keys=False, timeout=15, auth_timeout=20)
    del auth
    sftp = client.open_sftp()
    emit({"status": "connected", "mode": "read_only_inspection"})
    for raw in sys.stdin:
        try:
            req = json.loads(raw)
            action = req.get("action")
            if action == "close":
                break
            if action == "exec":
                command = req["command"]
                if re.search(r"\b(rm|mv|cp|touch|mkdir|chmod|chown|tee|sed\s+-i|npm|npx|php|artisan|pip|systemctl|service|mysql|psql|sqlite3|curl|wget)\b|[>]", command):
                    raise ValueError("Inspection command rejected")
                _, stdout, stderr = client.exec_command(command, timeout=30)
                emit({"id": req.get("id"), "stdout": redact(stdout.read(150000).decode("utf-8", "replace")),
                      "stderr": redact(stderr.read(10000).decode("utf-8", "replace")), "exit": stdout.channel.recv_exit_status()})
            elif action in ("list", "read"):
                path = req["path"]
                if not path.startswith("/mnt/ct101-var/") or "/../" in path:
                    raise ValueError("Path outside inspection target")
                if Path(path).name.startswith(".env") or any(part in path for part in ("/.git/", "/private/", "/.ssh/")):
                    raise ValueError("Sensitive path not read")
                if action == "list":
                    emit({"id": req.get("id"), "path": path, "entries": [{"name": x.filename, "size": x.st_size, "mode": x.st_mode} for x in sftp.listdir_attr(path)]})
                else:
                    with sftp.open(path, "r") as source:
                        content = source.read(req.get("max_bytes", 100000)).decode("utf-8", "replace")
                    lines = content.splitlines()
                    start = req.get("start", 1)
                    end = req.get("end", len(lines))
                    excerpt = "\n".join(f"{i+1}: {line}" for i, line in enumerate(lines) if start <= i + 1 <= end)
                    emit({"id": req.get("id"), "path": path, "text": redact(excerpt)})
            else:
                raise ValueError("Unknown inspection action")
        except Exception as error:
            emit({"id": req.get("id") if isinstance(req, dict) else None, "error": type(error).__name__ + ": " + str(error)})
finally:
    client.close()
