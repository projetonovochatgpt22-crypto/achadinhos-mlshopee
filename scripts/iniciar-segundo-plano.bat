@echo off
cd /d "%~dp0\.."
start "" /B .venv\Scripts\pythonw.exe run.py
timeout /t 3 >nul
start "" http://127.0.0.1:8000
echo Robô rodando em segundo plano. Para encerrar: scripts\parar.bat
