"""Mercado Livre — API oficial (developers.mercadolivre.com.br).

Busca de produtos: endpoints oficiais com token OAuth da SUA aplicação
(crie em https://developers.mercadolivre.com.br/devcenter). Fluxo Authorization Code + refresh_token.

LIMITAÇÃO DOCUMENTADA (links de afiliado):
  O Programa de Afiliados e Criadores do Mercado Livre NÃO publica API para gerar links de afiliado.
  Os links oficiais são criados na Central de Afiliados / Barra de Afiliados e carregam os
  parâmetros de rastreamento `matt_word` (sua etiqueta) e `matt_tool` (seu identificador).
  Alternativa adotada (sem scraping de área logada e sem senha):
    - o usuário gera UM link na Central e informa no painel os valores de matt_word e matt_tool;
    - o robô monta o link individual de cada produto (permalink oficial do item + esses parâmetros);
    - a publicação de ML só é liberada depois que o usuário marca "formato confirmado" no painel
      (após verificar, na Central, que cliques desse formato são creditados).
  Comissão: o ML não informa comissão por produto via API. O painel aceita a tabela oficial de
  comissões por categoria -> valor marcado como "estimada"; sem tabela -> "desconhecida".
"""
import asyncio
import time
from urllib.parse import urlencode, urlparse, urlunparse, parse_qsl

from .. import ajustes, config, db
from ..http import requisitar

API = "https://api.mercadolibre.com"
AUTH = "https://auth.mercadolivre.com.br/authorization"
SITE = "MLB"

# Categorias raiz do MLB (IDs públicos da API /sites/MLB/categories)
CATEGORIAS = {
    "MLB1000": "Eletrônicos, Áudio e Vídeo",
    "MLB1051": "Celulares e Telefones",
    "MLB1648": "Informática",
    "MLB1574": "Casa, Móveis e Decoração",
    "MLB5726": "Eletrodomésticos",
    "MLB1246": "Beleza e Cuidado Pessoal",
    "MLB1430": "Calçados, Roupas e Bolsas",
    "MLB263532": "Ferramentas",
    "MLB1384": "Bebês",
    "MLB1132": "Brinquedos e Hobbies",
    "MLB1276": "Esportes e Fitness",
    "MLB1144": "Games",
}


class MLErro(Exception):
    pass


def configurado() -> bool:
    return bool(config.get("ML_CLIENT_ID") and config.get("ML_CLIENT_SECRET"))


def conectado() -> bool:
    return bool((db.kv_get("ml_token") or {}).get("refresh_token"))


def url_autorizacao() -> str:
    return AUTH + "?" + urlencode({"response_type": "code", "client_id": config.get("ML_CLIENT_ID"),
                                   "redirect_uri": config.get("ML_REDIRECT_URI")})


async def _token_req(dados: dict) -> dict:
    r = await requisitar("POST", f"{API}/oauth/token", data={
        "client_id": config.get("ML_CLIENT_ID"), "client_secret": config.get("ML_CLIENT_SECRET"), **dados},
        headers={"Accept": "application/json"})
    j = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.status_code != 200 or "access_token" not in j:
        raise MLErro(f"OAuth falhou (HTTP {r.status_code}): {j.get('message') or r.text[:200]}")
    j["expira_em"] = int(time.time()) + int(j.get("expires_in", 21600)) - 300
    db.kv_set("ml_token", j)
    return j


async def trocar_codigo(code: str) -> dict:
    return await _token_req({"grant_type": "authorization_code", "code": code.strip(),
                             "redirect_uri": config.get("ML_REDIRECT_URI")})


_lock_token = asyncio.Lock()


async def access_token() -> str:
    async with _lock_token:
        tok = db.kv_get("ml_token") or {}
        if not tok.get("refresh_token"):
            raise MLErro("Mercado Livre não conectado (Contas de Afiliados > Conectar).")
        if tok.get("expira_em", 0) <= time.time():
            tok = await _token_req({"grant_type": "refresh_token", "refresh_token": tok["refresh_token"]})
        return tok["access_token"]


_ultima = 0.0


async def get(caminho: str, params=None, auth=True):
    global _ultima
    espera = 0.35 - (time.monotonic() - _ultima)
    if espera > 0:
        await asyncio.sleep(espera)
    _ultima = time.monotonic()
    cab = {"Accept": "application/json"}
    if auth:
        cab["Authorization"] = f"Bearer {await access_token()}"
    r = await requisitar("GET", API + caminho, params=params, headers=cab)
    if r.status_code == 401 and auth:
        tok = db.kv_get("ml_token") or {}
        tok["expira_em"] = 0
        db.kv_set("ml_token", tok)
        cab["Authorization"] = f"Bearer {await access_token()}"
        r = await requisitar("GET", API + caminho, params=params, headers=cab)
    if r.status_code >= 400:
        raise MLErro(f"GET {caminho} -> HTTP {r.status_code}: {r.text[:200]}")
    return r.json()


def comissao_categoria(cat_raiz: str | None):
    tabela = ajustes.get("ml_tabela_comissao") or {}
    v = tabela.get(cat_raiz or "")
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def normalizar(r: dict, cat_raiz: str | None = None) -> dict:
    preco = r.get("price")
    orig = r.get("original_price")
    desc = round((orig - preco) / orig * 100, 1) if orig and preco and orig > preco else 0.0
    pct = comissao_categoria(cat_raiz)
    rep = None
    vend = r.get("seller") or {}
    if isinstance(vend.get("seller_reputation"), dict):
        rep = vend["seller_reputation"].get("level_id")
    if r.get("official_store_id"):
        rep = "loja_oficial"
    img = r.get("thumbnail") or ""
    if r.get("pictures"):
        img = r["pictures"][0].get("secure_url") or img
    img = img.replace("http://", "https://").replace("-I.jpg", "-O.jpg")
    return {
        "plataforma": "mercadolivre",
        "item_id": r["id"],
        "titulo": (r.get("title") or "").strip(),
        "imagem": img,
        "link_original": r.get("permalink"),
        "categoria": cat_raiz or r.get("category_id"),
        "loja": vend.get("nickname"),
        "seller_id": vend.get("id"),
        "preco": preco,
        "preco_original": orig if desc else None,
        "preco_original_fonte": "plataforma" if desc else None,
        "desconto_pct": desc,
        "comissao_pct": pct,
        "comissao_valor": round(preco * pct / 100, 2) if pct is not None and preco else None,
        "comissao_status": "estimada_tabela" if pct is not None else "desconhecida",
        "vendas": r.get("sold_quantity"),
        "avaliacao": None,
        "num_avaliacoes": None,
        "reputacao_vendedor": rep,
        "estoque": r.get("available_quantity"),
        "frete_gratis": int(bool((r.get("shipping") or {}).get("free_shipping"))),
        "cupom": None,
        "oferta_fim": None,
        "condicao": r.get("condition"),
        "status_item": r.get("status"),
    }


async def buscar(q=None, categoria=None, offset=0, limite=50):
    params = {"offset": offset, "limit": limite}
    if q:
        params["q"] = q
    if categoria:
        params["category"] = categoria
    dados = await get(f"/sites/{SITE}/search", params)
    return [normalizar(r, categoria) for r in dados.get("results") or []]


async def tendencias(categoria=None) -> list[str]:
    caminho = f"/trends/{SITE}" + (f"/{categoria}" if categoria else "")
    try:
        return [t["keyword"] for t in await get(caminho) if t.get("keyword")]
    except MLErro:
        return []


async def detalhes(ids: list[str]) -> dict:
    """Revalida preço/estoque/status em lote (até 20 por chamada)."""
    saida = {}
    for i in range(0, len(ids), 20):
        lote = ids[i:i + 20]
        for r in await get("/items", {"ids": ",".join(lote),
                                      "attributes": "id,price,original_price,available_quantity,status,permalink,pictures,condition"}):
            if r.get("code") == 200:
                saida[r["body"]["id"]] = r["body"]
    return saida


async def enriquecer(prod: dict):
    """Avaliações e reputação do vendedor (chamadas extras só para candidatos já pré-aprovados)."""
    try:
        rv = await get(f"/reviews/item/{prod['item_id']}", {"limit": 1})
        prod["avaliacao"] = rv.get("rating_average") or None
        prod["num_avaliacoes"] = (rv.get("paging") or {}).get("total")
    except MLErro:
        pass


def resumir(texto: str, limite: int = 220) -> str:
    t = " ".join((texto or "").split())
    if len(t) <= limite:
        return t
    corte = t[:limite]
    fim = max(corte.rfind(". "), corte.rfind("! "))
    return corte[:fim + 1] if fim > limite * 0.5 else corte.rsplit(" ", 1)[0] + "…"


async def nome_loja(seller_id) -> str | None:
    """Apelido público do vendedor (GET /users/{id}); a busca nem sempre traz o nome."""
    try:
        return (await get(f"/users/{int(seller_id)}")).get("nickname")
    except (MLErro, ValueError, TypeError):
        return None


async def descricao(item_id: str) -> str:
    """Descrição oficial do anúncio (GET /items/{id}/description), resumida."""
    d = await get(f"/items/{item_id}/description")
    return resumir(d.get("plain_text") or "")


def montar_link(permalink: str) -> str | None:
    word, tool = config.get("ML_AFILIADO_MATT_WORD"), config.get("ML_AFILIADO_MATT_TOOL")
    if not (word and tool and permalink):
        return None
    p = urlparse(permalink)
    qs = [(k, v) for k, v in parse_qsl(p.query) if k not in ("matt_word", "matt_tool")]
    qs += [("matt_word", word), ("matt_tool", tool)]
    return urlunparse(p._replace(query=urlencode(qs), fragment=""))


def link_valido(link: str) -> bool:
    if not link:
        return False
    p = urlparse(link)
    q = dict(parse_qsl(p.query))
    host = p.hostname or ""
    return (p.scheme == "https" and ("mercadolivre.com.br" in host or "mercadolibre.com" in host)
            and q.get("matt_word") == config.get("ML_AFILIADO_MATT_WORD")
            and q.get("matt_tool") == config.get("ML_AFILIADO_MATT_TOOL"))


async def testar_conexao() -> dict:
    eu = await get("/users/me")
    return {"ok": True, "detalhe": f"Conectado como {eu.get('nickname')} (id {eu.get('id')})."}
