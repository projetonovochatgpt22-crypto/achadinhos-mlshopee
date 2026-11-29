"""Geração e validação de links de afiliado (por produto e por canal/campanha)."""
import json

from . import ajustes, db
from .fontes import mercadolivre as ml, shopee


class LinkErro(Exception):
    pass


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
