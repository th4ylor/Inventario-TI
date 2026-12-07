"""Prepara arquivos locais para revisão. Não conecta nem instala no ERP."""
import shutil
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parent.parent
target = root / "dist" / "casanova"
controller = target / "App" / "Controller"
view = target / "App" / "View" / "inventario_ti"
assets = target / "public" / "inventario-ti"
for folder in (controller, view, assets):
    folder.mkdir(parents=True, exist_ok=True)
shutil.copyfile(root / "integration/casanova/Inventario_ti.php", controller / "Inventario_ti.php")
shutil.copyfile(root / "integration/casanova/show.php", view / "show.php")
shutil.copyfile(root / "web/index.html", view / "index.html")
for name in ("app.js", "app.css", "mark.svg"):
    shutil.copyfile(root / "web" / name, assets / name)
archive = root / "dist" / "integracao-casanova-revisao.zip"
with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as output:
    for path in sorted(target.rglob("*")):
        if path.is_file():
            output.write(path, path.relative_to(target))
print(f"Pacote local para revisão: {archive}")
