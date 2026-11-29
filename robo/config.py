"""Credenciais (arquivo .env / variáveis de ambiente) e caminhos.

Segredos ficam SOMENTE no .env (ou nas variáveis de ambiente do servidor).
O painel pode gravar no .env, mas nunca devolve o valor completo de um segredo.
"""
import os
import sys
import threading
from pathlib import Path

# No executável (.exe), dados e .env ficam ao lado do arquivo .exe (e não na pasta temporária do pacote).
RAIZ = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
ENV_PATH = Path(os.environ.get("ROBO_ENV_FILE", RAIZ / ".env"))
DADOS = Path(os.environ.get("ROBO_DADOS", RAIZ / "dados"))
DB_PATH = Path(os.environ.get("ROBO_DB", DADOS / "robo.db"))

# Chaves aceitas pelo painel (whitelist: nada fora disso é gravado no .env).
CHAVES = {
    "SHOPEE_APP_ID": False,
    "SHOPEE_APP_SECRET": True,
    "SHOPEE_API_URL": False,
    "ML_CLIENT_ID": False,
    "ML_CLIENT_SECRET": True,
    "ML_REDIRECT_URI": False,
    "ML_AFILIADO_MATT_WORD": False,
    "ML_AFILIADO_MATT_TOOL": False,
    "TELEGRAM_BOT_TOKEN": True,
    "WHATSAPP_TOKEN": True,
    "WHATSAPP_PHONE_NUMBER_ID": False,
    "WHATSAPP_TEMPLATE": False,
    "WHATSAPP_TEMPLATE_IDIOMA": False,
    "PAINEL_SENHA": True,
}
_lock = threading.Lock()
SENHA_MIN = 12


def senha_ok(v: str) -> bool:
    return len(v or "") >= SENHA_MIN


def ocultar(texto: str) -> str:
    """Remove valores de segredos de mensagens/logs (ex.: token do Telegram dentro de URLs)."""
    texto = str(texto)
    for k, secreto in CHAVES.items():
        v = os.environ.get(k, "")
        if secreto and len(v) >= 6:
            texto = texto.replace(v, "••••")
    return texto


def _ler_arquivo() -> dict:
    vals = {}
    if ENV_PATH.exists():
        for linha in ENV_PATH.read_text(encoding="utf-8").splitlines():
            linha = linha.strip()
            if not linha or linha.startswith("#") or "=" not in linha:
                continue
            k, v = linha.split("=", 1)
            vals[k.strip()] = v.strip().strip('"').strip("'")
    return vals


def carregar():
    """Carrega o .env para os.environ sem sobrescrever variáveis já definidas no sistema."""
    for k, v in _ler_arquivo().items():
        os.environ.setdefault(k, v)


def get(chave: str, padrao: str = "") -> str:
    return os.environ.get(chave, padrao).strip()


def salvar(novos: dict):
    """Grava chaves permitidas no .env (valor vazio = mantém o atual)."""
    nova_senha = str(novos.get("PAINEL_SENHA") or "").strip()
    if nova_senha and not nova_senha.startswith("••••") and not senha_ok(nova_senha):
        raise ValueError(f"PAINEL_SENHA precisa ter pelo menos {SENHA_MIN} caracteres")
    with _lock:
        vals = _ler_arquivo()
        for k, v in novos.items():
            if k not in CHAVES or v is None:
                continue
            v = str(v).strip().replace("\n", "")
            if v == "" or v.startswith("••••"):
                continue
            vals[k] = v
            os.environ[k] = v
        linhas = ["# Gerado pelo painel do Robô de Achadinhos. NÃO compartilhe este arquivo."]
        linhas += [f"{k}={v}" for k, v in vals.items()]
        ENV_PATH.write_text("\n".join(linhas) + "\n", encoding="utf-8")
        try:
            os.chmod(ENV_PATH, 0o600)
        except OSError:
            pass


def mascarado(chave: str) -> str:
    v = get(chave)
    if not v:
        return ""
    if CHAVES.get(chave):
        return "••••" + v[-4:] if len(v) > 8 else "••••"
    return v


def visao_publica() -> dict:
    return {k: mascarado(k) for k in CHAVES}
