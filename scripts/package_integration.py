"""Prepara arquivos locais para revisão. Não conecta nem instala no ERP."""
import shutil
import zipfile
from pathlib import Path

RAIZ_DO_PROJETO = Path(__file__).resolve().parent.parent
DIRETORIO_DE_REVISAO = RAIZ_DO_PROJETO / "dist" / "casanova"
DIRETORIO_DO_CONTROLADOR = DIRETORIO_DE_REVISAO / "App" / "Controller"
DIRETORIO_DA_TELA = DIRETORIO_DE_REVISAO / "App" / "View" / "inventario_ti"
DIRETORIO_DOS_RECURSOS = DIRETORIO_DE_REVISAO / "public" / "inventario-ti"
CAMINHO_DO_PACOTE = RAIZ_DO_PROJETO / "dist" / "integracao-casanova-revisao.zip"


def criar_diretorios():
    """Cria a estrutura de diretórios esperada pelo ERP Casa Nova."""
    for diretorio in (DIRETORIO_DO_CONTROLADOR, DIRETORIO_DA_TELA, DIRETORIO_DOS_RECURSOS):
        diretorio.mkdir(parents=True, exist_ok=True)


def copiar_arquivos_da_integracao():
    """Copia o controlador, a tela e os recursos compartilhados para revisão."""
    arquivos_para_copiar = (
        (RAIZ_DO_PROJETO / "integration/casanova/Inventario_ti.php", DIRETORIO_DO_CONTROLADOR / "Inventario_ti.php"),
        (RAIZ_DO_PROJETO / "integration/casanova/show.php", DIRETORIO_DA_TELA / "show.php"),
        (RAIZ_DO_PROJETO / "web/index.html", DIRETORIO_DA_TELA / "index.html"),
    )
    for origem, destino in arquivos_para_copiar:
        shutil.copyfile(origem, destino)

    for nome_do_recurso in ("app.js", "app.css", "theme.js", "liquid-glass.js", "mark.svg", "casa-nova-hero.png"):
        shutil.copyfile(RAIZ_DO_PROJETO / "web" / nome_do_recurso, DIRETORIO_DOS_RECURSOS / nome_do_recurso)


def criar_pacote_de_revisao():
    """Empacota os arquivos preparados sem instalá-los no ERP."""
    with zipfile.ZipFile(CAMINHO_DO_PACOTE, "w", zipfile.ZIP_DEFLATED) as pacote:
        for caminho in sorted(DIRETORIO_DE_REVISAO.rglob("*")):
            if caminho.is_file():
                pacote.write(caminho, caminho.relative_to(DIRETORIO_DE_REVISAO))


def main():
    criar_diretorios()
    copiar_arquivos_da_integracao()
    criar_pacote_de_revisao()
    print(f"Pacote local para revisão: {CAMINHO_DO_PACOTE}")


if __name__ == "__main__":
    main()
