"""Empacota apenas fontes e instruções; exclui dados, segredos e dependências."""

import hashlib
import zipfile
from pathlib import Path


RAIZ_DO_PROJETO = Path(__file__).resolve().parent.parent
DIRETORIO_DE_DISTRIBUICAO = RAIZ_DO_PROJETO / "dist"
CAMINHO_DO_PACOTE = DIRETORIO_DE_DISTRIBUICAO / "inventario-ti-casanova.zip"

ARQUIVOS_DA_RAIZ = (
    "README.md",
    "requirements.txt",
    "server.py",
    "manage.py",
    "iniciar.ps1",
    "INICIAR.cmd",
    "CONFIGURAR.cmd",
    ".env.example",
    ".gitignore",
)
DIRETORIOS_DE_CODIGO = ("inventory", "web", "integration", "scripts", "docs", "tests")
PARTES_EXCLUIDAS = {"data", ".dependencies", ".venv", ".env"}
EXTENSOES_EXCLUIDAS = {".pyc", ".sqlite3", ".db"}


def selecionar_arquivos_da_versao():
    """Seleciona fontes e instruções seguras para incluir na distribuição."""
    arquivos = [RAIZ_DO_PROJETO / nome for nome in ARQUIVOS_DA_RAIZ]

    for diretorio in DIRETORIOS_DE_CODIGO:
        arquivos.extend(
            path
            for path in (RAIZ_DO_PROJETO / diretorio).rglob("*")
            if path.is_file()
            and "__pycache__" not in path.parts
            and path.suffix not in EXTENSOES_EXCLUIDAS
        )

    pacote_de_revisao = DIRETORIO_DE_DISTRIBUICAO / "integracao-casanova-revisao.zip"
    if pacote_de_revisao.exists():
        arquivos.append(pacote_de_revisao)

    return arquivos


def criar_pacote(arquivos):
    """Grava os arquivos da versão no pacote em uma ordem estável."""
    DIRETORIO_DE_DISTRIBUICAO.mkdir(exist_ok=True)

    with zipfile.ZipFile(CAMINHO_DO_PACOTE, "w", zipfile.ZIP_DEFLATED) as pacote:
        for caminho in sorted(arquivos):
            caminho_no_pacote = Path("inventario-ti") / caminho.relative_to(RAIZ_DO_PROJETO)
            pacote.write(caminho, caminho_no_pacote)


def verificar_pacote():
    """Confere a integridade do pacote e impede a inclusão de dados locais."""
    with zipfile.ZipFile(CAMINHO_DO_PACOTE) as pacote:
        if pacote.testzip() is not None:
            raise RuntimeError("Integridade do pacote inválida")

        for nome_no_pacote in pacote.namelist():
            if PARTES_EXCLUIDAS.intersection(Path(nome_no_pacote).parts):
                raise RuntimeError("Arquivo privado incluído indevidamente")


def gravar_soma_de_verificacao():
    """Grava e devolve o resumo SHA-256 do pacote de distribuição."""
    resumo = hashlib.sha256(CAMINHO_DO_PACOTE.read_bytes()).hexdigest()
    caminho_do_resumo = CAMINHO_DO_PACOTE.with_suffix(".zip.sha256")
    caminho_do_resumo.write_text(
        f"{resumo}  {CAMINHO_DO_PACOTE.name}\n", encoding="ascii"
    )
    return resumo


def main():
    arquivos = selecionar_arquivos_da_versao()
    criar_pacote(arquivos)
    verificar_pacote()
    resumo = gravar_soma_de_verificacao()
    print(
        f"Pacote verificado: {CAMINHO_DO_PACOTE}\n"
        f"Arquivos: {len(arquivos)}\n"
        f"SHA-256: {resumo}"
    )


if __name__ == "__main__":
    main()
