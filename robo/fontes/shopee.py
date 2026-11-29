"""Shopee — Affiliate Open API oficial (GraphQL).

Credenciais: AppID e Secret obtidos em https://affiliate.shopee.com.br/open_api (Conta de afiliado
> Open API). Assinatura: SHA256(AppId + Timestamp + Payload + Secret), cabeçalho
  Authorization: SHA256 Credential=<AppId>, Timestamp=<ts>, Signature=<hex>

Recursos usados (todos oficiais):
  - productOfferV2      -> pesquisa de ofertas com taxa de comissão, preço, vendas, avaliação
  - generateShortLink   -> link de afiliado individual por produto, com subIds (rastreio por canal)
  - conversionReport    -> comissões reais (estimadas x concluídas)
"""
import asyncio
import hashlib
import json
import time
from urllib.parse import urlparse

from .. import config, db
from ..http import requisitar

URL_PADRAO = "https://open-api.affiliate.shopee.com.br/graphql"
HOSTS_LINK_AFILIADO = ("s.shopee.com.br", "shope.ee", "shopee.com.br")

SORT_RELEVANCIA, SORT_MAIS_VENDIDOS, SORT_PRECO_DESC, SORT_PRECO_ASC, SORT_COMISSAO = 1, 2, 3, 4, 5
LIST_TODOS, LIST_MAIOR_COMISSAO, LIST_MAIS_VENDIDOS = 0, 1, 2

CAMPOS_OFERTA = """itemId productName imageUrl productLink offerLink price priceMin priceMax
 priceDiscountRate commissionRate sellerCommissionRate shopeeCommissionRate commission sales
 ratingStar shopId shopName shopType productCatIds periodStartTime periodEndTime"""


class ShopeeErro(Exception):
    def __init__(self, msg, codigo=None):
        super().__init__(msg)
        self.codigo = codigo


def configurado() -> bool:
    return bool(config.get("SHOPEE_APP_ID") and config.get("SHOPEE_APP_SECRET"))


def assinar(app_id: str, secret: str, corpo: str, ts: int) -> str:
    assinatura = hashlib.sha256(f"{app_id}{ts}{corpo}{secret}".encode("utf-8")).hexdigest()
    return f"SHA256 Credential={app_id}, Timestamp={ts}, Signature={assinatura}"


_ultima_chamada = 0.0


async def graphql(query: str, variaveis: dict | None = None) -> dict:
    global _ultima_chamada
    if not configurado():
        raise ShopeeErro("Credenciais Shopee não configuradas (Contas de Afiliados).")
    # ritmo mínimo entre chamadas para não estourar limite da API
    espera = 1.2 - (time.monotonic() - _ultima_chamada)
    if espera > 0:
        await asyncio.sleep(espera)
    _ultima_chamada = time.monotonic()
    payload = {"query": query}
    if variaveis:
        payload["variables"] = variaveis
    corpo = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    ts = int(time.time())
    cab = {"Authorization": assinar(config.get("SHOPEE_APP_ID"), config.get("SHOPEE_APP_SECRET"), corpo, ts),
           "Content-Type": "application/json"}
    r = await requisitar("POST", config.get("SHOPEE_API_URL") or URL_PADRAO, content=corpo.encode("utf-8"), headers=cab)
    try:
        dados = r.json()
    except ValueError:
        raise ShopeeErro(f"Resposta inválida HTTP {r.status_code}: {r.text[:200]}")
    if dados.get("errors"):
        e = dados["errors"][0]
        cod = (e.get("extensions") or {}).get("code")
        if cod == 10030:  # limite de requisições
            await asyncio.sleep(30)
        raise ShopeeErro(f"{e.get('message')} (código {cod})", cod)
    return dados.get("data") or {}


def _f(v, padrao=None):
    try:
        return float(v) if v not in (None, "") else padrao
    except (TypeError, ValueError):
        return padrao


def normalizar(n: dict) -> dict:
    preco = _f(n.get("priceMin")) or _f(n.get("price"))
    taxa = _f(n.get("commissionRate"))
    desc = _f(n.get("priceDiscountRate"), 0) or 0
    if 0 < desc < 1:
        desc *= 100
    preco_orig = round(preco / (1 - desc / 100), 2) if preco and 0 < desc < 95 else None
    comissao_valor = _f(n.get("commission"))
    if comissao_valor is None and taxa is not None and preco:
        comissao_valor = round(preco * taxa, 2)
    tipos = n.get("shopType") or []
    rep = "loja_oficial" if 1 in tipos else ("indicada" if (2 in tipos or 4 in tipos) else "comum")
    cats = n.get("productCatIds") or []
    fim = int(n.get("periodEndTime") or 0) or None
    return {
        "plataforma": "shopee",
        "item_id": str(n.get("itemId")),
        "titulo": (n.get("productName") or "").strip(),
        "imagem": n.get("imageUrl"),
        "link_original": n.get("productLink"),
        "categoria": str(cats[0]) if cats else None,
        "loja": n.get("shopName"),
        "preco": preco,
        "preco_max": _f(n.get("priceMax")),
        "preco_original": preco_orig,
        "preco_original_fonte": "plataforma" if preco_orig else None,
        "desconto_pct": round(desc, 1) if preco_orig else 0.0,
        "comissao_pct": round(taxa * 100, 2) if taxa is not None else None,
        "comissao_valor": comissao_valor,
        "comissao_status": "informada_api" if taxa is not None else "desconhecida",
        "vendas": int(_f(n.get("sales"), 0) or 0),
        "avaliacao": _f(n.get("ratingStar")),
        "num_avaliacoes": None,
        "reputacao_vendedor": rep,
        "estoque": None,
        "frete_gratis": None,
        "cupom": None,
        "oferta_fim": fim,
        "offer_link": n.get("offerLink"),
        "shop_id": n.get("shopId"),
    }


async def buscar_ofertas(keyword=None, sort=SORT_RELEVANCIA, list_type=None, pagina=1, limite=50,
                         item_id=None, categoria_id=None):
    args = [f"sortType:{int(sort)}", f"page:{int(pagina)}", f"limit:{int(limite)}"]
    vars_ = {}
    decl = []
    if keyword:
        decl.append("$kw:String")
        args.append("keyword:$kw")
        vars_["kw"] = keyword
    if list_type is not None:
        args.append(f"listType:{int(list_type)}")
    if item_id:
        args.append(f"itemId:{int(item_id)}")
    if categoria_id:
        args.append(f"productCatId:{int(categoria_id)}")
    cab = f"query Busca({','.join(decl)})" if decl else "query Busca"
    q = f"{cab}{{productOfferV2({','.join(args)}){{nodes{{{CAMPOS_OFERTA}}} pageInfo{{page limit hasNextPage}}}}}}"
    dados = await graphql(q, vars_ or None)
    bloco = dados.get("productOfferV2") or {}
    nos = bloco.get("nodes") or []
    return [normalizar(n) for n in nos], bool((bloco.get("pageInfo") or {}).get("hasNextPage"))


async def consultar_item(item_id):
    itens, _ = await buscar_ofertas(item_id=item_id, limite=1)
    return itens[0] if itens else None


def _sub_id(txt: str) -> str:
    # subIds aceitam apenas letras/números
    return "".join(c for c in (txt or "") if c.isalnum())[:50]


async def gerar_link(url_original: str, sub_ids: list[str]) -> str:
    subs = [_sub_id(s) for s in sub_ids][:5]
    q = "mutation Link($u:String!,$s:[String]){generateShortLink(input:{originUrl:$u,subIds:$s}){shortLink}}"
    dados = await graphql(q, {"u": url_original, "s": subs})
    link = ((dados.get("generateShortLink") or {}).get("shortLink") or "").strip()
    if not link:
        raise ShopeeErro("generateShortLink não retornou link")
    return link


def link_parece_afiliado(link: str) -> bool:
    try:
        host = urlparse(link).hostname or ""
    except ValueError:
        return False
    return link.startswith("https://") and any(host == h or host.endswith("." + h) for h in HOSTS_LINK_AFILIADO)


async def validar_link(link: str) -> bool:
    """Confere formato e se o link curto responde com redirecionamento válido para a Shopee."""
    if not link_parece_afiliado(link):
        return False
    try:
        r = await requisitar("GET", link, tentativas=2)
    except Exception:
        return False
    if r.status_code in (301, 302, 303, 307, 308):
        destino = r.headers.get("location", "")
        return "shopee" in (urlparse(destino).hostname or "")
    return r.status_code == 200


async def testar_conexao() -> dict:
    itens, _ = await buscar_ofertas(keyword="fone bluetooth", limite=1)
    return {"ok": True, "detalhe": f"API respondeu ({len(itens)} oferta(s) de teste)."}


async def sincronizar_conversoes(dias=30) -> int:
    """Lê o relatório oficial de conversões. 'concluida' = pedido completo (comissão aprovada);
    demais = pendente (comissão estimada)."""
    fim = int(time.time())
    inicio = fim - dias * 86400
    total = 0
    for status in ("ALL", "COMPLETE"):
        scroll = ""
        for _ in range(20):
            q = ("{conversionReport(purchaseTimeStart:%d,purchaseTimeEnd:%d,scrollId:%s,limit:500,orderStatus:%s)"
                 "{nodes{checkoutId purchaseTime estimatedTotalCommission grossCommission cappedCommission}"
                 " pageInfo{scrollId hasNextPage}}}") % (inicio, fim, json.dumps(scroll), status)
            dados = (await graphql(q)).get("conversionReport") or {}
            for n in dados.get("nodes") or []:
                chave = f"shopee:{n.get('checkoutId')}"
                st = "concluida" if status == "COMPLETE" else "pendente"
                db.execute(
                    """INSERT INTO conversoes(chave,plataforma,data_compra,comissao_estimada,comissao_bruta,status,bruto,atualizado_em)
                       VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(chave) DO UPDATE SET
                       comissao_estimada=excluded.comissao_estimada, comissao_bruta=excluded.comissao_bruta,
                       status=CASE WHEN excluded.status='concluida' THEN 'concluida' ELSE conversoes.status END,
                       atualizado_em=excluded.atualizado_em""",
                    (chave, "shopee", int(n.get("purchaseTime") or 0), _f(n.get("estimatedTotalCommission")),
                     _f(n.get("grossCommission")), st, json.dumps(n), int(time.time())))
                total += 1
            pi = dados.get("pageInfo") or {}
            if not pi.get("hasNextPage"):
                break
            scroll = pi.get("scrollId") or ""
    return total
