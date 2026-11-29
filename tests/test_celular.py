"""Caminho A: painel acessado pelo celular (mesmo núcleo/regras; aba Achadinhos é só leitura)."""
import base64
import importlib.util
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from robo import analise, config, db
from tests.test_robo import oferta

SENHA = "senha-forte-123"


@pytest.fixture
def cli(monkeypatch):
    from robo import web
    monkeypatch.setenv("PAINEL_SENHA", SENHA)
    web._falhas.clear()
    return TestClient(web.app, headers={"Authorization": "Basic " + base64.b64encode(f"x:{SENHA}".encode()).decode()})


def test_achadinhos_filtros_e_link_somente_validado(cli):
    a = analise.registrar(oferta())                                   # aprovado, sem link ainda
    d = analise.registrar(oferta(item_id="2", titulo="Panela X", avaliacao=2.0))  # descartado
    e = analise.registrar(oferta(item_id="3", titulo="Mouse Gamer RGB"))
    db.execute("UPDATE produtos SET status='publicado', ultima_publicacao=? WHERE id=?", (db.agora(), e["id"]))
    db.execute("INSERT INTO links_afiliado(produto_id,canal_id,sub_id,link,metodo,validado,criado_em) VALUES(?,1,'x','https://s.shopee.com.br/ok','t',1,?)", (e["id"], db.agora()))
    db.execute("INSERT INTO links_afiliado(produto_id,canal_id,sub_id,link,metodo,validado,criado_em) VALUES(?,1,'y','https://s.shopee.com.br/naovalidado','t',0,?)", (a["id"], db.agora()))

    aprov = {i["id"]: i for i in cli.get("/api/achadinhos").json()}
    assert set(aprov) == {a["id"], e["id"]}                           # descartado não aparece em "aprovados"
    assert aprov[a["id"]]["link_afiliado"] is None                    # link não validado nunca é exibido
    assert aprov[e["id"]]["link_afiliado"] == "https://s.shopee.com.br/ok"
    assert [i["id"] for i in cli.get("/api/achadinhos?filtro=enviados").json()] == [e["id"]]
    desc = cli.get("/api/achadinhos?filtro=descartados").json()
    assert [i["id"] for i in desc] == [d["id"]] and "avaliação" in desc[0]["motivo"]
    assert [i["id"] for i in cli.get("/api/achadinhos?filtro=todos&q=Mouse").json()] == [e["id"]]
    assert len(cli.get("/api/achadinhos?filtro=todos&limite=1&offset=1").json()) == 1


def test_detalhe_historico(cli):
    r = analise.registrar(oferta())
    db.execute("INSERT INTO compartilhamentos(produto_id,meio,link,data) VALUES(?,?,?,?)", (r["id"], "whatsapp", "x", db.agora()))
    d = cli.get(f"/api/produtos/{r['id']}/detalhe").json()
    assert d["precos"][0]["preco"] == 59.9 and d["compartilhamentos"][0]["meio"] == "whatsapp" and d["envios"] == []
    assert cli.get("/api/produtos/999/detalhe").status_code == 404


def test_achadinhos_exige_login(monkeypatch):
    from robo import web
    monkeypatch.setenv("PAINEL_SENHA", SENHA)
    web._falhas.clear()
    assert TestClient(web.app).get("/api/achadinhos").status_code == 401


def _preparar():
    caminho = Path(__file__).resolve().parent.parent / "scripts" / "preparar_celular.py"
    spec = importlib.util.spec_from_file_location("preparar_celular", caminho)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_preparar_celular_exige_senha_forte(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "ENV_PATH", tmp_path / ".env")
    monkeypatch.setenv("PAINEL_SENHA", "")  # registra o estado original para ser restaurado ao fim do teste
    mod = _preparar()
    respostas = iter(["curta", "curta", "uma-senha-bem-forte", "outra", "uma-senha-bem-forte", "uma-senha-bem-forte"])
    msgs = []
    assert mod.garantir_senha(entrada=lambda _: next(respostas), saida=msgs.append)
    assert config.get("PAINEL_SENHA") == "uma-senha-bem-forte"
    assert "PAINEL_SENHA=uma-senha-bem-forte" in (tmp_path / ".env").read_text()
    assert any("12" in m for m in msgs) and any("não conferem" in m for m in msgs)
    assert mod.garantir_senha(entrada=lambda _: pytest.fail("não deve perguntar de novo"), saida=msgs.append)


def test_ip_local_formato():
    import run
    ip = run.ip_local()
    assert ip is None or (ip.count(".") == 3 and not ip.startswith("127."))
