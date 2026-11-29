import asyncio
import base64
from urllib.parse import unquote

import pytest
from fastapi.testclient import TestClient

from robo import ajustes, analise, db, mensagens
from robo import motor as mmod
from robo.fontes import mercadolivre as ml, shopee
from tests.test_robo import oferta


@pytest.fixture(autouse=True)
def _modo_afiliado(banco):
    """Estes testes cobrem o modo AFILIADO (estrutura preservada); o modo vitrine tem testes próprios."""
    ajustes.salvar({"modo_vitrine": False})


def canal(destino, tipo="telegram"):
    db.execute("INSERT INTO canais(tipo,nome,destino) VALUES(?,?,?)", (tipo, "c", destino))
    return db.one("SELECT * FROM canais ORDER BY id DESC LIMIT 1")


def test_modo_assistente_so_chat_privado():
    aj = ajustes.todos()
    assert aj["modo_assistente"] is True
    assert mmod.canal_permitido(canal("123456789"), aj)[0]
    assert not mmod.canal_permitido(canal("-1001234"), aj)[0]          # grupo/canal
    assert not mmod.canal_permitido(canal("@meucanal"), aj)[0]
    assert not mmod.canal_permitido(canal("5511999999999", "whatsapp"), aj)[0]  # API paga
    r = analise.registrar(oferta())
    assert mmod.motor.enfileirar(r["id"]) == 1  # só o chat privado recebe item na fila
    assert db.scalar("SELECT COUNT(*) FROM fila") == 1
    aj["modo_assistente"] = False
    assert mmod.canal_permitido(canal("-1001234"), aj)[0]  # funcionalidade original preservada


def test_envio_privado_com_botoes_whatsapp(monkeypatch):
    c = canal("123456789")
    r = analise.registrar(oferta())
    mmod.motor.enfileirar(r["id"])
    enviados = []

    async def link(url, subs):
        return "https://s.shopee.com.br/abc"

    async def ok(_):
        return True

    async def envio(chat, txt, img, botoes=None):
        enviados.append((chat, txt, img, botoes))
        return "1"
    monkeypatch.setattr(shopee, "gerar_link", link)
    monkeypatch.setattr(shopee, "validar_link", ok)
    monkeypatch.setattr(mmod.telegram, "enviar", envio)
    assert asyncio.run(mmod.motor.publicar_item(db.one("SELECT * FROM fila"), c))
    chat, txt, img, botoes = enviados[0]
    assert chat == "123456789" and img == "https://x/i.jpg"
    wa = botoes[0][0]["url"]
    assert wa.startswith("https://wa.me/?text=") and "https://s.shopee.com.br/abc" in unquote(wa)
    assert "#publi" in unquote(wa)
    assert botoes[1][1]["copy_text"]["text"] == "https://s.shopee.com.br/abc"


def test_limite_diario_e_categorias():
    ajustes.salvar({"categorias_ativas": ["Cozinha"]})
    cs = mmod.motor.consultas("mercadolivre")
    assert ("categoria", "MLB5726") in cs and ("categoria", "MLB1051") not in cs
    assert all(c[0] == "termo" for c in mmod.motor.consultas("shopee"))  # sem listas gerais
    assert ("termo", "air fryer", shopee.SORT_COMISSAO) in mmod.motor.consultas("shopee")
    ajustes.salvar({"categorias_ativas": []})
    assert ("lista", shopee.LIST_MAIOR_COMISSAO, shopee.SORT_COMISSAO) in mmod.motor.consultas("shopee")


def test_descricao_resumida_e_mensagem_cabe():
    longo = "Liquidificador potente com 12 velocidades. " * 30
    d = ml.resumir(longo)
    assert len(d) <= 221 and d.endswith(".")
    m = mensagens.gerar(oferta(descricao=d), "https://s.shopee.com.br/x")
    assert d[:30] in m and len(m) <= 1024
    m = mensagens.gerar(oferta(titulo="X" * 140, descricao="Y" * 900), "https://s.shopee.com.br/x")
    assert len(m) <= 1024 and "#publi" in m
    url = mensagens.url_whatsapp(mensagens.texto_simples(m) + "\n⭐ " + "z" * 3000, limite=1900)
    assert "#publi" in unquote(url)


SENHA = "senha-forte-123"


@pytest.fixture
def cli(monkeypatch):
    from robo import web
    monkeypatch.setenv("PAINEL_SENHA", SENHA)
    web._falhas.clear()
    return TestClient(web.app, headers={"Authorization": "Basic " + base64.b64encode(f"x:{SENHA}".encode()).decode()})


def test_painel_compartilhar(cli, monkeypatch):
    r = analise.registrar(oferta())

    async def link(url, subs):
        assert "whatsapp" in subs
        return "https://s.shopee.com.br/wa"

    async def ok(_):
        return True
    monkeypatch.setattr(shopee, "gerar_link", link)
    monkeypatch.setattr(shopee, "validar_link", ok)
    lista = cli.get("/api/compartilhar").json()
    assert lista and lista[0]["id"] == r["id"]
    pub = cli.post(f"/api/produtos/{r['id']}/publicacao").json()
    assert pub["ok"] and "https://s.shopee.com.br/wa" in pub["texto"] and pub["wa_url"].startswith("https://wa.me/?text=")
    assert cli.post(f"/api/produtos/{r['id']}/compartilhado", json={"meio": "whatsapp"}).json()["ok"]
    assert cli.get("/api/compartilhar").json()[0]["compartilhado_em"]


def test_imagem_proxy_so_https(cli, monkeypatch):
    r = analise.registrar(oferta(imagem="http://169.254.169.254/x"))
    assert cli.get(f"/api/produtos/{r['id']}/imagem").status_code == 404
