@echo off
chcp 65001 >nul
cd /d "%~dp0\.."
if not exist ".venv\Scripts\python.exe" (
  echo Rode primeiro scripts\instalar.bat
  pause & exit /b 1
)
echo ==============================================
echo   Robo de Achadinhos - acesso pelo CELULAR
echo ==============================================
.venv\Scripts\python scripts\preparar_celular.py || (echo Senha nao configurada. & pause & exit /b 1)
echo.
echo Se o Windows perguntar sobre o Firewall, permita o acesso em "Redes privadas".
echo No celular, abra o endereco exibido abaixo (mesmo Wi-Fi) ou o IP do Tailscale.
echo Mantenha esta janela aberta. Para encerrar: feche a janela ou Ctrl+C.
echo.
set ROBO_HOST=0.0.0.0
.venv\Scripts\python run.py
pause
