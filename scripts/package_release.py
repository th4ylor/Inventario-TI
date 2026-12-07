"""Empacota apenas fontes e instruções; exclui dados, segredos e dependências."""
import hashlib
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parent.parent
dist = root / "dist"
dist.mkdir(exist_ok=True)
archive = dist / "inventario-ti-casanova.zip"
files = []
for name in ("README.md", "requirements.txt", "server.py", "manage.py", "iniciar.ps1", "INICIAR.cmd", "CONFIGURAR.cmd", ".env.example", ".gitignore"):
    files.append(root / name)
for name in ("inventory", "web", "integration", "scripts", "docs", "tests"):
    files.extend(path for path in (root / name).rglob("*") if path.is_file() and "__pycache__" not in path.parts and path.suffix not in (".pyc", ".sqlite3", ".db"))
integration = dist / "integracao-casanova-revisao.zip"
if integration.exists():
    files.append(integration)
with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as package:
    for path in sorted(files):
        package.write(path, Path("inventario-ti") / path.relative_to(root))
with zipfile.ZipFile(archive) as package:
    if package.testzip() is not None:
        raise RuntimeError("Integridade do pacote inválida")
    for name in package.namelist():
        if any(part in ("data", ".dependencies", ".venv", ".env") for part in Path(name).parts):
            raise RuntimeError("Arquivo privado incluído indevidamente")
digest = hashlib.sha256(archive.read_bytes()).hexdigest()
archive.with_suffix(".zip.sha256").write_text(digest + "  " + archive.name + "\n", encoding="ascii")
print(f"Pacote verificado: {archive}\nArquivos: {len(files)}\nSHA-256: {digest}")
