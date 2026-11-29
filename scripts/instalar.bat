@echo off
chcp 65001 >nul
cd /d "%~dp0\.."
echo ==============================================
echo   Robo de Achadinhos - instalacao (gratuita)
echo ==============================================
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (where python >nul 2>nul && set "PY=python")
if not defined PY (
  echo [ERRO] Python nao encontrado.
  echo Instale o Python 3.10 ou mais novo em https://www.python.org/downloads/
  echo e marque a opcao "Add python.exe to PATH" na primeira tela do instalador.
  pause & exit /b 1
)
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" || (
  echo [ERRO] Seu Python e antigo. Instale o 3.10 ou mais novo em https://www.python.org/downloads/
  pause & exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo Criando ambiente isolado .venv ...
  %PY% -m venv .venv || (echo [ERRO] Falha ao criar .venv & pause & exit /b 1)
)
echo Instalando dependencias gratuitas (fastapi, uvicorn, httpx)...
.venv\Scripts\python -m pip install --upgrade pip >nul
.venv\Scripts\python -m pip install -r requirements.txt || (echo [ERRO] Falha ao instalar dependencias & pause & exit /b 1)
if not exist ".env" (
  copy ".env.example" ".env" >nul
  echo Arquivo .env criado VAZIO. Preencha as credenciais pelo painel ^(Contas de Afiliados^).
)
if not exist "dados" mkdir dados
echo.
echo Instalado com sucesso!
echo Para abrir: clique duas vezes em scripts\iniciar.bat
pause
