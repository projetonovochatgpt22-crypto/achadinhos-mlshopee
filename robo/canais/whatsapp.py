"""WhatsApp Business Cloud API oficial (Meta) — módulo independente, DESATIVADO por padrão.

Limitações reais da plataforma (documentadas no README):
  - Mensagens iniciadas pela empresa fora da janela de 24h exigem MODELO (template) aprovado pela Meta.
  - Modelos de categoria MARKETING são COBRADOS por mensagem pela Meta -> custo recorrente.
  - Envio só para números que deram consentimento (opt-in). Sem envio para grupos comuns.
Modelo esperado (crie no WhatsApp Manager), categoria Marketing, idioma pt_BR:
  Cabeçalho: IMAGEM | Corpo: "{{1}}\n\nPor apenas {{2}}\n\nConfira: {{3}}\n\nLink de afiliado." 
"""
import os

from .. import config
from ..http import requisitar
from .base import CanalErro

VERSAO = os.environ.get("WHATSAPP_API_VERSION", "v23.0")


def configurado() -> bool:
    return bool(config.get("WHATSAPP_TOKEN") and config.get("WHATSAPP_PHONE_NUMBER_ID") and config.get("WHATSAPP_TEMPLATE"))


async def _post(dados: dict) -> dict:
    url = f"https://graph.facebook.com/{VERSAO}/{config.get('WHATSAPP_PHONE_NUMBER_ID')}/messages"
    r = await requisitar("POST", url, json=dados, tentativas=2,
                         headers={"Authorization": f"Bearer {config.get('WHATSAPP_TOKEN')}"})
    j = r.json() if r.content else {}
    if r.status_code >= 400:
        err = j.get("error") or {}
        raise CanalErro(f"WhatsApp: {err.get('message', r.status_code)} (código {err.get('code')})",
                        repetir=r.status_code in (429,) or r.status_code >= 500)
    return j


async def enviar(destinos: str, titulo: str, preco_txt: str, link: str, imagem: str | None) -> str:
    if not configurado():
        raise CanalErro("WhatsApp não configurado", repetir=False)
    ids = []
    comps = []
    if imagem:
        comps.append({"type": "header", "parameters": [{"type": "image", "image": {"link": imagem}}]})
    comps.append({"type": "body", "parameters": [{"type": "text", "text": titulo[:200]},
                                                 {"type": "text", "text": preco_txt},
                                                 {"type": "text", "text": link}]})
    for numero in [d.strip() for d in destinos.split(",") if d.strip()]:
        j = await _post({"messaging_product": "whatsapp", "to": numero, "type": "template",
                         "template": {"name": config.get("WHATSAPP_TEMPLATE"),
                                      "language": {"code": config.get("WHATSAPP_TEMPLATE_IDIOMA") or "pt_BR"},
                                      "components": comps}})
        ids += [m.get("id") for m in j.get("messages", [])]
    return ",".join(i for i in ids if i)


async def testar(_=None) -> dict:
    url = f"https://graph.facebook.com/{VERSAO}/{config.get('WHATSAPP_PHONE_NUMBER_ID')}"
    r = await requisitar("GET", url, params={"fields": "display_phone_number,verified_name"},
                         headers={"Authorization": f"Bearer {config.get('WHATSAPP_TOKEN')}"}, tentativas=2)
    j = r.json()
    if r.status_code >= 400:
        raise CanalErro(f"WhatsApp: {(j.get('error') or {}).get('message')}", repetir=False)
    return {"ok": True, "detalhe": f"Número {j.get('display_phone_number')} ({j.get('verified_name')})."}
