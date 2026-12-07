@echo off
cd /d "%~dp0"
python -m venv .venv
if errorlevel 1 goto erro
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto erro
echo Configuracao concluida. Use INICIAR.cmd e abra http://127.0.0.1:8790
pause
exit /b 0
:erro
echo A configuracao falhou. Confira se Python 3.12 ou mais recente esta instalado e ha acesso a internet.
pause
exit /b 1
