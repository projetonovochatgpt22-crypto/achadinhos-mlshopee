import pytest
import asyncio
import hashlib
import json

from robo import ajustes, analise, db, links, mensagens
from robo.fontes import mercadolivre as ml, shopee


@pytest.fixture(autouse=True)
def _modo_afiliado(banco):
    """Estes testes cobrem o modo AFILIADO (estrutura preservada); o modo vitrine tem testes próprios."""
    ajustes.salvar({"modo_vitrine": False})


def oferta(**kw):
    base = dict(plataforma="shopee", item_id="1", titulo="Fone Bluetooth TWS Pro", imagem="https://x/i.jpg",
                link_original="https://shopee.com.br/p-i.1.1", preco=59.9, preco_original=129.9,
                preco_original_fonte="plataforma", desconto_pct=53.9, comissao_pct=12.0, comissao_valor=7.19,
                comissao_status="informada_api", vendas=3000, avaliacao=4.8, reputacao_vendedor="indicada")
    base.update(kw)
    return base


def test_assinatura_shopee():
    h = shopee.assinar("123", "seg", '{"query":"x"}', 1700000000)
    esperado = hashlib.sha256(b'1231700000000{"query":"x"}seg').hexdigest()
    assert h == f"SHA256 Credential=123, Timestamp=1700000000, Signature={esperado}"


def test_normalizar_shopee_calcula_comissao_e_preco_anterior():
    n = shopee.normalizar({"itemId": 9, "productName": "Liquidificador", "priceMin": "150.00", "priceMax": "150.00",
                           "commissionRate": "0.12", "priceDiscountRate": 50, "sales": 10, "ratingStar": "4.9",
                           "shopType": [1], "productLink": "https://shopee.com.br/x"})
    assert n["comissao_pct"] == 12.0 and n["comissao_valor"] == 18.0
    assert n["preco_original"] == 300.0 and n["comissao_status"] == "informada_api"
    assert n["reputacao_vendedor"] == "loja_oficial"
    sem = shopee.normalizar({"itemId": 1, "priceMin": "10"})
    assert sem["comissao_status"] == "desconhecida" and sem["preco_original"] is None


def test_link_ml_com_etiqueta(monkeypatch):
    monkeypatch.setenv("ML_AFILIADO_MATT_WORD", "minhatag")
    monkeypatch.setenv("ML_AFILIADO_MATT_TOOL", "123")
    l = ml.montar_link("https://produto.mercadolivre.com.br/MLB-1-x_JM?a=1#f")
    assert "matt_word=minhatag" in l and "matt_tool=123" in l and "#" not in l
    assert ml.link_valido(l) and not ml.link_valido("https://produto.mercadolivre.com.br/MLB-1")
    assert shopee.link_parece_afiliado("https://s.shopee.com.br/abc") and not shopee.link_parece_afiliado("https://evil.com/s.shopee.com.br")


def test_comissao_ml_desconhecida_sem_tabela():
    n = ml.normalizar({"id": "MLB1", "price": 100, "original_price": 150, "permalink": "https://x"}, "MLB1051")
    assert n["comissao_status"] == "desconhecida" and n["desconto_pct"] == 33.3
    ajustes.salvar({"ml_tabela_comissao": {"MLB1051": 8}})
    n = ml.normalizar({"id": "MLB1", "price": 100, "permalink": "https://x"}, "MLB1051")
    assert n["comissao_status"] == "estimada_tabela" and n["comissao_valor"] == 8.0


def test_pontuacao_prioriza_valor_absoluto():
    a = analise.pontuar(oferta(preco=150, comissao_pct=12, comissao_valor=18))
    b = analise.pontuar(oferta(preco=10, comissao_pct=20, comissao_valor=2))
    assert 0 <= b < a <= 100


def test_aprovacao_e_descarte():
    r = analise.registrar(oferta())
    assert r["aprovado"], r
    r = analise.registrar(oferta(item_id="2", avaliacao=3.0))
    assert r["status"] == "descartado" and "avaliação" in r["motivo"]
    r = analise.registrar(oferta(item_id="3", preco_original=None, desconto_pct=0))
    assert r["motivo"] == "desconto insuficiente"
    ajustes.salvar({"comissao_desconhecida": "bloquear"})
    r = analise.registrar(oferta(item_id="4", comissao_status="desconhecida", comissao_pct=None, comissao_valor=None))
    assert r["motivo"] == "comissão desconhecida"


def test_promocao_falsa_detectada_pelo_historico():
    r = analise.registrar(oferta(preco_original=None, desconto_pct=0))
    pid = r["id"]
    db.execute("DELETE FROM historico_precos")
    for d in range(5):
        db.execute("INSERT INTO historico_precos VALUES(?,?,?,?)", (pid, 60.0, None, db.agora() - (d + 1) * 86400))
    r = analise.registrar(oferta(preco=59.9, preco_original=199.9, desconto_pct=70))
    assert r["status"] == "descartado" and "suspeita" in r["motivo"]


def test_nao_republica_sem_melhora_e_republica_com_queda():
    r = analise.registrar(oferta())
    db.execute("UPDATE produtos SET status='publicado', ultima_publicacao=?, preco_ultima_publicacao=59.9 WHERE id=?", (db.agora(), r["id"]))
    assert analise.registrar(oferta())["status"] == "publicado"
    assert analise.registrar(oferta(preco=49.9))["aprovado"]


def test_duplicata_por_titulo():
    ajustes.salvar({"modo_assistente": False})  # modo original: publicação em grupo
    from robo.motor import motor
    db.execute("INSERT INTO canais(tipo,nome,destino) VALUES('telegram','g','-100')")
    r = analise.registrar(oferta())
    motor.enfileirar(r["id"])
    r2 = analise.registrar(oferta(item_id="99", titulo="Fone Bluetooth TWS Pro"))
    assert r2["motivo"] == "produto equivalente já na fila/publicado"


def test_mensagem_sem_dados_inventados():
    m = mensagens.gerar(oferta(preco_original=None, desconto_pct=0), "https://s.shopee.com.br/x")
    assert "De:" not in m and "OFF" not in m and "link de afiliado" in m and "https://s.shopee.com.br/x" in m
    m = mensagens.gerar(oferta(titulo="X" * 900), "https://s.shopee.com.br/x")
    assert len(m) <= 1024 and "De:" in m and "54% OFF" in m


def test_fluxo_publicacao(monkeypatch):
    ajustes.salvar({"modo_assistente": False})  # modo original: publicação em grupo
    from robo import motor as mmod
    db.execute("INSERT INTO canais(tipo,nome,destino,campanha) VALUES('telegram','g','-100','g1')")
    r = analise.registrar(oferta())
    assert mmod.motor.enfileirar(r["id"]) == 1
    enviados = []

    async def fake_link(url, subs):
        return "https://s.shopee.com.br/ok"

    async def fake_valida(link):
        return True

    async def fake_envio(chat, txt, img, botoes=None):
        enviados.append((chat, txt))
        return "55"
    monkeypatch.setattr(shopee, "gerar_link", fake_link)
    monkeypatch.setattr(shopee, "validar_link", fake_valida)
    monkeypatch.setattr(mmod.telegram, "enviar", fake_envio)
    item = db.one("SELECT * FROM fila")
    canal = db.one("SELECT * FROM canais")
    assert asyncio.run(mmod.motor.publicar_item(item, canal))
    assert enviados and "https://s.shopee.com.br/ok" in enviados[0][1]
    assert db.one("SELECT status FROM produtos")["status"] == "publicado"
    assert db.scalar("SELECT COUNT(*) FROM publicacoes") == 1


def test_publicacao_bloqueada_sem_link_confirmado():
    ajustes.salvar({"modo_assistente": False})  # modo original: publicação em grupo
    from robo import motor as mmod
    db.execute("INSERT INTO canais(tipo,nome,destino) VALUES('telegram','g','-100')")
    r = analise.registrar(oferta(plataforma="mercadolivre", item_id="MLB1"))
    mmod.motor.enfileirar(r["id"])
    ok = asyncio.run(mmod.motor.publicar_item(db.one("SELECT * FROM fila"), db.one("SELECT * FROM canais")))
    assert not ok and db.one("SELECT status FROM fila")["status"] == "bloqueado"
