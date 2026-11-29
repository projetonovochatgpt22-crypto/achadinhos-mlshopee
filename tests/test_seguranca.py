import base64

import pytest
from fastapi.testclient import TestClient

from robo import config, db

SENHA = "senha-forte-123"


@pytest.fixture
def cli(monkeypatch):
    from robo import web
    monkeypatch.setenv("PAINEL_SENHA", SENHA)
    web._falhas.clear()
    return TestClient(web.app)  # sem "with": não inicia o motor


def auth(s=SENHA):
    return {"Authorization": "Basic " + base64.b64encode(f"x:{s}".encode()).decode()}


def test_tudo_exige_login_menos_saude(cli):
    for rota in ["/", "/api/status", "/api/backup", "/api/credenciais", "/api/erros", "/api/produtos"]:
        assert cli.get(rota).status_code == 401, rota
        assert cli.get(rota, headers=auth("errada-errada")).status_code == 401, rota
    assert cli.post("/api/robo", json={"robo_ligado": True}).status_code == 401
    assert cli.get("/saude").json() == {"ok": True}


def test_backup_com_login(cli):
    r = cli.get("/api/backup", headers=auth())
    assert r.status_code == 200 and r.content[:15] == b"SQLite format 3"


def test_bloqueio_forca_bruta(cli):
    for _ in range(10):
        cli.get("/api/status", headers=auth("tentativa-errada"))
    assert cli.get("/api/status", headers=auth()).status_code == 429


def test_csrf_outra_origem_bloqueada(cli):
    h = {**auth(), "Origin": "https://site-malicioso.com"}
    assert cli.post("/api/garimpar/shopee", headers=h).status_code == 403
    assert cli.post("/api/garimpar/shopee", headers={**auth(), "Origin": "http://testserver"}).status_code == 200


def test_senha_curta_rejeitada_e_segredo_oculto_nos_erros(monkeypatch):
    with pytest.raises(ValueError):
        config.salvar({"PAINEL_SENHA": "curta"})
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123456:SEGREDO-DO-BOT")
    db.erro("telegram", "falhou https://api.telegram.org/bot123456:SEGREDO-DO-BOT/sendPhoto")
    assert "SEGREDO" not in db.one("SELECT mensagem FROM erros")["mensagem"]
