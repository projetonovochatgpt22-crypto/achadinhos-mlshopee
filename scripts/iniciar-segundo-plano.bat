@echo off
chcp 65001 >nul
cd /d "%~dp0\.."
if not exist ".venv\Scripts\pythonw.exe" (
  echo Rode primeiro scripts\instalar.bat
  pause & exit /b 1
)
start "" /B .venv\Scripts\pythonw.exe run.py
timeout /t 4 >nul
start "" http://127.0.0.1:8000
echo Robo rodando em segundo plano (sem janela). Para encerrar: scripts\parar.bat
timeout /t 5 >nul
