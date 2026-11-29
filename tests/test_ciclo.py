"""Versão nuvem (robo.ciclo): mesma engine, envio só ao Telegram privado, página só com link validado."""
import json

import pytest

from robo import ajustes, ciclo, db
from robo.fontes import mercadolivre as ml, shopee
from robo import motor as mmod
from tests.test_robo import oferta


@pytest.fixture
def ambiente(monkeypatch, tmp_path):
    monkeypatch.setenv("SHOPEE_APP_ID", "id-teste")
    monkeypatch.setenv("SHOPEE_APP_SECRET", "segredo-teste")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:token-teste")
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.delenv("ML_CODE", raising=False)
    ajustes.salvar({"horario_inicio": 0, "horario_fim": 24})
    enviados = []

    async def buscar_ofertas(**kw):
        return [oferta(item_id="10"), oferta(item_id="11", titulo="Air Fryer 4L Digital", preco=289.9,
                                             preco_original=499.9, desconto_pct=42),
                oferta(item_id="12", titulo="Produto ruim", avaliacao=2.5)], False

    async def gerar_link(url, subs):
        return f"https://s.shopee.com.br/{subs[0]}"

    async def validar(link):
        return True

    async def chats():
        return [{"chat_id": "987654321", "nome": "Eu"}]

    async def enviar(chat, txt, img, botoes=None):
        enviados.append(chat)
        return "1"

    async def nada(*a, **k):
        return None
    monkeypatch.setattr(shopee, "buscar_ofertas", buscar_ofertas)
    monkeypatch.setattr(shopee, "gerar_link", gerar_link)
    monkeypatch.setattr(shopee, "validar_link", validar)
    monkeypatch.setattr(mmod.telegram, "chats_privados", chats)
    monkeypatch.setattr(mmod.telegram, "enviar", enviar)
    monkeypatch.setattr(ciclo.asyncio, "sleep", nada)
    monkeypatch.setattr(mmod.asyncio, "sleep", nada)
    return enviados, tmp_path


def test_ciclo_completo(ambiente):
    enviados, tmp = ambiente
    assert ciclo.main(["--saida", str(tmp / "site"), "--ajustes", str(tmp / "nao-existe.json")]) == 0
    assert enviados and set(enviados) == {"987654321"}            # só o chat privado detectado
    assert db.scalar("SELECT COUNT(*) FROM publicacoes") == 2       # os 2 aprovados; o ruim não
    d = json.loads((tmp / "site" / "achadinhos.json").read_text(encoding="utf-8"))
    por_status = {i["titulo"]: i for i in d["itens"]}
    assert por_status["Produto ruim"]["status"] == "descartado" and por_status["Produto ruim"]["link_afiliado"] is None
    env = [i for i in d["itens"] if i["status"] == "publicado"]
    assert len(env) == 2 and all(i["link_afiliado"].startswith("https://s.shopee.com.br/") for i in env)
    assert all("#publi" in i["texto_whatsapp"] for i in env)
    assert d["resumo"]["enviados_24h"] == 2
    # segunda rodada: nada repetido
    enviados.clear()
    ciclo.main(["--saida", str(tmp / "site")])
    assert enviados == [] and db.scalar("SELECT COUNT(*) FROM publicacoes") == 2


def test_sem_link_validado_nao_envia_nem_mostra(ambiente, monkeypatch):
    enviados, tmp = ambiente

    async def invalido(link):
        return False
    monkeypatch.setattr(shopee, "validar_link", invalido)
    ciclo.main(["--saida", str(tmp / "site")])
    assert enviados == []
    d = json.loads((tmp / "site" / "achadinhos.json").read_text(encoding="utf-8"))
    assert all(i["link_afiliado"] is None and i["texto_whatsapp"] is None for i in d["itens"])


def test_grupo_nunca_recebe(ambiente, monkeypatch):
    enviados, tmp = ambiente
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "-1001234567")         # grupo informado por engano
    ciclo.main(["--saida", str(tmp / "site")])
    assert enviados == []                                           # modo assistente bloqueia


def test_ajustes_do_arquivo_e_limite_diario(ambiente):
    enviados, tmp = ambiente
    (tmp / "aj.json").write_text(json.dumps({"max_ofertas_dia": 1}), encoding="utf-8")
    ciclo.main(["--saida", str(tmp / "site"), "--ajustes", str(tmp / "aj.json")])
    assert len(enviados) == 1 and ajustes.get("max_ofertas_dia") == 1


def test_conecta_ml_com_codigo(ambiente, monkeypatch):
    enviados, tmp = ambiente
    monkeypatch.setenv("ML_CLIENT_ID", "cid")
    monkeypatch.setenv("ML_CLIENT_SECRET", "csec")
    monkeypatch.setenv("ML_CODE", "https://github.com/x/y?code=TG-abc123&state=1")
    recebido = []

    async def trocar(code):
        recebido.append(code)
        db.kv_set("ml_token", {"refresh_token": "r", "access_token": "a", "expira_em": db.agora() + 3600})
    monkeypatch.setattr(ml, "trocar_codigo", trocar)

    async def buscar(**kw):
        return []
    monkeypatch.setattr(ml, "buscar", buscar)
    ciclo.main(["--saida", str(tmp / "site")])
    assert recebido == ["TG-abc123"] and ml.conectado()
