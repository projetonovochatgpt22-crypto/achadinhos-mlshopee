"""Telegram — Bot API oficial (https://core.telegram.org/bots/api).
Crie o bot com @BotFather, adicione-o ao grupo/canal como administrador e informe o chat_id
(ex.: -1001234567890 ou @meucanal)."""
from .. import config
from ..http import requisitar
from .base import CanalErro


def configurado() -> bool:
    return bool(config.get("TELEGRAM_BOT_TOKEN"))


async def chamar(metodo: str, dados: dict) -> dict:
    tok = config.get("TELEGRAM_BOT_TOKEN")
    if not tok:
        raise CanalErro("TELEGRAM_BOT_TOKEN não configurado", repetir=False)
    r = await requisitar("POST", f"https://api.telegram.org/bot{tok}/{metodo}", json=dados, tentativas=2)
    try:
        j = r.json()
    except ValueError:
        raise CanalErro(f"Telegram HTTP {r.status_code}")
    if not j.get("ok"):
        desc = j.get("description", "")
        espera = (j.get("parameters") or {}).get("retry_after", 0)
        permanente = r.status_code in (401, 403) or "chat not found" in desc
        raise CanalErro(f"Telegram: {desc}", repetir=not permanente, espera=espera)
    return j["result"]


async def enviar(chat_id: str, texto_html: str, imagem: str | None, botoes: list | None = None) -> str:
    extra = {"reply_markup": {"inline_keyboard": botoes}} if botoes else {}
    if imagem:
        try:
            r = await chamar("sendPhoto", {"chat_id": chat_id, "photo": imagem, "caption": texto_html,
                                           "parse_mode": "HTML", **extra})
            return str(r.get("message_id"))
        except CanalErro as e:
            # imagem rejeitada pelo Telegram -> envia só texto (mantém a publicação)
            msg = str(e).lower()
            if not e.repetir or not any(t in msg for t in ("photo", "image", "file", "wrong type")):
                raise
    r = await chamar("sendMessage", {"chat_id": chat_id, "text": texto_html, "parse_mode": "HTML",
                                     "link_preview_options": {"is_disabled": False}, **extra})
    return str(r.get("message_id"))


async def testar(chat_id: str | None = None) -> dict:
    eu = await chamar("getMe", {})
    det = f"Bot @{eu.get('username')} ativo."
    if chat_id:
        chat = await chamar("getChat", {"chat_id": chat_id})
        det += f" Chat '{chat.get('title') or chat.get('username')}' acessível."
    return {"ok": True, "detalhe": det}


async def chats_privados() -> list[dict]:
    """Lista quem mandou mensagem ao bot em conversa privada (para descobrir SEU chat_id).
    Basta enviar /start ao bot no Telegram e clicar em "Detectar" no painel."""
    vistos = {}
    for u in await chamar("getUpdates", {"limit": 100, "allowed_updates": ["message"]}):
        chat = (u.get("message") or {}).get("chat") or {}
        if chat.get("type") == "private":
            nome = " ".join(x for x in (chat.get("first_name"), chat.get("last_name")) if x)
            vistos[chat["id"]] = {"chat_id": str(chat["id"]), "nome": nome or chat.get("username") or "", "usuario": chat.get("username")}
    return list(vistos.values())
