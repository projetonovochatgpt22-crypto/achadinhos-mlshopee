"""Geração e validação de links de afiliado (por produto e por canal/campanha)."""
import json

from . import ajustes, db
from .fontes import mercadolivre as ml, shopee


class LinkErro(Exception):
    pass


PARAMS_AFILIADO = ("matt_word", "matt_tool", "tracking_id", "utm_source", "utm_medium", "utm_campaign",
                   "af_siteid", "pid", "mmp_pid", "smtt", "aff_id", "affiliate", "sub_id")
DOMINIOS = {"shopee": ("shopee.com.br",), "mercadolivre": ("mercadolivre.com.br", "mercadolibre.com")}


def link_original(prod: dict) -> str | None:
    """MODO VITRINE: link original da página do produto, sem nenhum parâmetro de afiliado/rastreio.
    Nunca usa offerLink (Shopee) nem etiqueta do ML. Retorna None se não houver link confiável."""
    from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
    url = (prod.get("link_original") or "").strip()
    try:
        u = urlparse(url)
    except ValueError:
        return None
    host = (u.hostname or "").lower()
    doms = DOMINIOS.get(prod.get("plataforma"), ())
    if u.scheme != "https" or not any(host == d or host.endswith("." + d) for d in doms):
        return None
    if host.startswith("s.") or "/sec/" in u.path:  # encurtadores de afiliado
        return None
    qs = [(k, v) for k, v in parse_qsl(u.query) if k.lower() not in PARAMS_AFILIADO]
    if prod.get("plataforma") == "shopee":
        qs = []  # a URL do produto Shopee não precisa de parâmetros
    return urlunparse(u._replace(query=urlencode(qs), fragment=""))


async def para_envio(prod: dict, canal: dict | None) -> str | None:
    """Link que vai na mensagem: original (vitrine) ou de afiliado validado (modo normal)."""
    if ajustes.get("modo_vitrine"):
        return link_original(prod)
    return await obter(prod, canal)


async def obter(prod: dict, canal: dict | None) -> str:
    """Retorna link de afiliado individual e validado. Levanta LinkErro se não for possível confirmar —
    nesse caso a publicação é bloqueada."""
    sub = (canal or {}).get("campanha") or f"canal{(canal or {}).get('id', 0)}"
    salvo = db.one("SELECT link FROM links_afiliado WHERE produto_id=? AND sub_id=? AND validado=1", (prod["id"], sub))
    if salvo:
        return salvo["link"]

    if prod["plataforma"] == "shopee":
        link, metodo = None, "generateShortLink"
        try:
            link = await shopee.gerar_link(prod["link_original"], [sub, "robo", (canal or {}).get("tipo", "")])
        except Exception as e:
            db.erro("links", f"Shopee generateShortLink falhou p/ {prod['item_id']}", repr(e))
            extra = json.loads(prod.get("extra") or "{}")
            link, metodo = extra.get("offer_link"), "offerLink(API)"
        if not link or not await shopee.validar_link(link):
            raise LinkErro("link Shopee não pôde ser confirmado")
    else:
        if not ajustes.get("ml_link_confirmado"):
            raise LinkErro("formato de link ML ainda não confirmado em Contas de Afiliados")
        link, metodo = ml.montar_link(prod["link_original"]), "permalink+etiqueta"
        if not ml.link_valido(link):
            raise LinkErro("etiqueta de afiliado ML ausente/inválida")

    db.execute("""INSERT INTO links_afiliado(produto_id,canal_id,sub_id,link,metodo,validado,criado_em)
                  VALUES(?,?,?,?,?,1,?) ON CONFLICT(produto_id,sub_id) DO UPDATE SET link=excluded.link,
                  metodo=excluded.metodo, validado=1, criado_em=excluded.criado_em""",
               (prod["id"], (canal or {}).get("id"), sub, link, metodo, db.agora()))
    db.execute("UPDATE produtos SET link_afiliado=?, link_status='validado' WHERE id=?", (link, prod["id"]))
    return link


def invalidar(produto_id: int):
    db.execute("UPDATE links_afiliado SET validado=0 WHERE produto_id=?", (produto_id,))
