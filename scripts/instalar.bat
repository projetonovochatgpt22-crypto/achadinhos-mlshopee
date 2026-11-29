@echo off
cd /d "%~dp0\.."
python -m venv .venv || (echo Instale o Python 3.10+ em python.org marcando "Add to PATH" & pause & exit /b 1)
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -r requirements.txt
echo.
echo Instalado! Use scripts\iniciar.bat (janela) ou scripts\iniciar-segundo-plano.bat
pause
