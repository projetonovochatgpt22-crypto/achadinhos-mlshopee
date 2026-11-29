@echo off
chcp 65001 >nul
cd /d "%~dp0\.."
if not exist ".venv\Scripts\python.exe" (
  echo Rode primeiro scripts\instalar.bat
  pause & exit /b 1
)
echo Abrindo o painel em http://127.0.0.1:8000 ...
echo Mantenha esta janela aberta. Para encerrar: feche a janela ou pressione Ctrl+C.
start "" http://127.0.0.1:8000
.venv\Scripts\python run.py
pause
