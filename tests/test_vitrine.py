"""MODO VITRINE: achadinhos no Telegram privado, sem nenhum link de afiliado."""
import asyncio
import base64
from urllib.parse import unquote

import pytest
from fastapi.testclient import TestClient

from robo import ajustes, analise, db, links, mensagens
from robo import motor as mmod
from robo.fontes import mercadolivre as ml, shopee
from tests.test_robo import oferta

SHOPEE_ORIG = "https://shopee.com.br/product/123/456?sp_atk=abc&utm_source=x"
ML_ORIG = "https://produto.mercadolivre.com.br/MLB-1-fone_JM?matt_word=xx&matt_tool=9&a=1"


def canal(destino, tipo="telegram"):
    db.execute("INSERT INTO canais(tipo,nome,destino) VALUES(?,?,?)", (tipo, "c", destino))
    return db.one("SELECT * FROM canais ORDER BY id DESC LIMIT 1")


@pytest.fixture
def sem_afiliado(monkeypatch):
    """Qualquer tentativa de gerar/validar link de afiliado faz o teste falhar."""
    async def proibido(*a, **k):
        raise AssertionError("link de afiliado não pode ser usado no modo vitrine")
    monkeypatch.setattr(shopee, "gerar_link", proibido)
    monkeypatch.setattr(shopee, "validar_link", proibido)
    monkeypatch.setattr(links, "obter", proibido)
    enviados = []

    async def envio(chat, txt, img, botoes=None):
        enviados.append({"chat": chat, "txt": txt, "img": img, "botoes": botoes})
        return "1"
    monkeypatch.setattr(mmod.telegram, "enviar", envio)
    return enviados


def test_padroes_vitrine_ligada_robo_desligado():
    aj = ajustes.todos()
    assert aj["modo_vitrine"] is True and aj["robo_ligado"] is False


def test_link_original_sem_parametros_de_afiliado():
    assert links.link_original({"plataforma": "shopee", "link_original": SHOPEE_ORIG}) == "https://shopee.com.br/product/123/456"
    l = links.link_original({"plataforma": "mercadolivre", "link_original": ML_ORIG})
    assert "matt_" not in l and l.startswith("https://produto.mercadolivre.com.br/MLB-1") and "a=1" in l
    for ruim in ("https://s.shopee.com.br/abc", "http://shopee.com.br/p", "https://evil.com/shopee.com.br",
                 "https://mercadolivre.com/sec/abc", None, ""):
        assert links.link_original({"plataforma": "shopee", "link_original": ruim}) is None


def test_envio_shopee_sem_afiliado_com_todos_os_campos(sem_afiliado):
    c = canal("123456789")
    r = analise.registrar(oferta(link_original=SHOPEE_ORIG, loja="Loja do Fone", reputacao_vendedor="loja_oficial",
                                 num_avaliacoes=812))
    assert mmod.motor.enfileirar(r["id"]) == 1
    assert asyncio.run(mmod.motor.publicar_item(db.one("SELECT * FROM fila"), c))
    e = sem_afiliado[0]
    t = e["txt"]
    assert e["chat"] == "123456789" and e["img"] == "https://x/i.jpg"           # foto
    assert "Fone Bluetooth TWS Pro" in t                                       # nome
    assert "R$ 59,90" in t and "R$ 129,90" in t and "54% OFF" in t             # preço, anterior, desconto
    assert "⭐ 4.8 (812 avaliações)" in t and "📦 3000 vendidos" in t           # avaliação e vendas
    assert "Loja: Loja do Fone (loja oficial)" in t and "Plataforma: Shopee" in t
    assert "https://shopee.com.br/product/123/456" in t
    assert "s.shopee" not in t and "#publi" not in t and "afiliado" not in t.lower()
    urls = [b.get("url", "") for linha in e["botoes"] for b in linha]
    assert all("s.shopee" not in unquote(u) and "matt_" not in unquote(u) for u in urls)
    pub = db.one("SELECT link FROM publicacoes")
    assert pub["link"] == "https://shopee.com.br/product/123/456"


def test_ml_sem_etiqueta_nem_confirmacao(sem_afiliado, monkeypatch):
    assert not ajustes.get("ml_link_confirmado")

    async def nome(_):
        return "LOJA_ML"
    monkeypatch.setattr(ml, "nome_loja", nome)
    c = canal("123456789")
    o = oferta(plataforma="mercadolivre", item_id="MLB1", link_original=ML_ORIG, loja=None, seller_id=55,
               comissao_pct=None, comissao_valor=None, comissao_status="desconhecida", vendas=None, avaliacao=4.7,
               num_avaliacoes=None)
    r = analise.registrar(o)
    assert r["aprovado"], r
    mmod.motor.enfileirar(r["id"])
    assert asyncio.run(mmod.motor.publicar_item(db.one("SELECT * FROM fila"), c))
    t = sem_afiliado[0]["txt"]
    assert "Loja: LOJA_ML" in t and "Plataforma: Mercado Livre" in t and "matt_" not in t
    assert "⭐ 4.7" in t and "avaliações" not in t and "vendidos" not in t  # ausentes -> omitidos


def test_sem_link_original_envia_assim_mesmo(sem_afiliado):
    c = canal("123456789")
    r = analise.registrar(oferta(link_original="https://s.shopee.com.br/x"))
    mmod.motor.enfileirar(r["id"])
    assert asyncio.run(mmod.motor.publicar_item(db.one("SELECT * FROM fila"), c))
    e = sem_afiliado[0]
    assert "🔗" not in e["txt"] and len(e["botoes"]) == 1  # só o botão de WhatsApp


def test_desconto_so_quando_verificavel():
    t = mensagens.gerar_vitrine(oferta(preco_original=None, desconto_pct=0, preco_original_fonte=None))
    assert "OFF" not in t and "De:" not in t
    t = mensagens.gerar_vitrine(oferta(preco_original_fonte=None))  # sem fonte confirmada
    assert "OFF" not in t


def test_vitrine_bloqueia_grupos_mesmo_sem_modo_assistente():
    ajustes.salvar({"modo_assistente": False})
    aj = ajustes.todos()
    assert not mmod.canal_permitido(canal("-1001234"), aj)[0]
    assert not mmod.canal_permitido(canal("@canal"), aj)[0]
    assert not mmod.canal_permitido(canal("5511999", "whatsapp"), aj)[0]
    assert mmod.canal_permitido(canal("123456789"), aj)[0]


def test_filtros_de_qualidade_e_preco_mantidos_comissao_ignorada():
    ajustes.salvar({"comissao_desconhecida": "bloquear", "comissao_min_pct": 50})
    sem_com = dict(comissao_pct=None, comissao_valor=None, comissao_status="desconhecida")
    assert analise.registrar(oferta(**sem_com))["aprovado"]
    assert analise.registrar(oferta(item_id="2", avaliacao=3.0))["status"] == "descartado"
    assert analise.registrar(oferta(item_id="3", preco=5.0))["motivo"] == "preço fora da faixa"
    a = analise.pontuar(oferta(comissao_valor=40, comissao_pct=20), sem_comissao=True)
    b = analise.pontuar(oferta(comissao_valor=1, comissao_pct=1), sem_comissao=True)
    assert a == b  # comissão não influencia a pontuação na vitrine


def test_nao_repete_produto(sem_afiliado):
    c = canal("123456789")
    r = analise.registrar(oferta())
    mmod.motor.enfileirar(r["id"])
    asyncio.run(mmod.motor.publicar_item(db.one("SELECT * FROM fila"), c))
    assert analise.registrar(oferta())["status"] == "publicado"           # mesmo produto
    assert analise.registrar(oferta(item_id="77"))["status"] == "descartado"  # mesmo título, outro anúncio


SENHA = "senha-forte-123"


def test_painel_vitrine(sem_afiliado, monkeypatch):
    from robo import web
    monkeypatch.setenv("PAINEL_SENHA", SENHA)
    web._falhas.clear()
    cli = TestClient(web.app, headers={"Authorization": "Basic " + base64.b64encode(f"x:{SENHA}".encode()).decode()})
    assert cli.get("/api/status").json()["modo_vitrine"] is True
    r = analise.registrar(oferta(link_original=SHOPEE_ORIG))
    pub = cli.post(f"/api/produtos/{r['id']}/publicacao").json()
    assert pub["ok"] and pub["vitrine"] and pub["link"] == "https://shopee.com.br/product/123/456"
    assert "#publi" not in pub["texto"]
    assert cli.post("/api/robo", json={"robo_ligado": True}).json()["robo_ligado"] is True
    assert cli.post("/api/robo", json={"robo_ligado": False}).json()["robo_ligado"] is False
    assert cli.post("/api/robo", json={"modo_vitrine": False}).json()["modo_vitrine"] is False


def test_rodada_ml_busca_avaliacao_de_quem_ficou_perto_da_nota(monkeypatch):
    base = oferta(plataforma="mercadolivre", item_id="MLB9", link_original=ML_ORIG, comissao_pct=None,
                  comissao_valor=None, comissao_status="desconhecida", vendas=None, avaliacao=None)

    async def buscar(**kw):
        return [dict(base)]

    async def enriquecer(o):
        o.update(avaliacao=4.9, num_avaliacoes=230)
    monkeypatch.setattr(ml, "buscar", buscar)
    monkeypatch.setattr(ml, "enriquecer", enriquecer)
    tot = asyncio.run(mmod.motor.rodada("mercadolivre"))
    p = db.one("SELECT status, avaliacao, num_avaliacoes FROM produtos WHERE item_id='MLB9'")
    assert tot["aprovados"] >= 1 and p["status"] == "aprovado" and p["avaliacao"] == 4.9
