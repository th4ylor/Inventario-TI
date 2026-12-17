@echo off
cd /d "%~dp0"
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11, 2) else 1)"
if errorlevel 1 goto versao
python -m venv .venv
if errorlevel 1 goto erro
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto erro
echo Configuracao concluida. Use INICIAR.cmd e abra http://127.0.0.1:8790
pause
exit /b 0
:erro
echo A configuracao falhou. Confira se Python 3.11.2 ou mais recente esta instalado e ha acesso a internet.
pause
exit /b 1
:versao
echo Este projeto requer Python 3.11.2 ou mais recente.
pause
exit /b 1
