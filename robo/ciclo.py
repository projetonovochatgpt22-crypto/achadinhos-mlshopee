"""Execução em lote (versão na nuvem, GitHub Actions): UMA rodada completa do MESMO motor do Windows.

    python -m robo.ciclo --saida site [--ajustes config/ajustes.json]

Pesquisa (Shopee e Mercado Livre) -> mesmas regras de análise/aprovação -> link de afiliado validado ->
envio SOMENTE ao seu Telegram privado -> exporta achadinhos.json para a página do celular.
Credenciais vêm das variáveis de ambiente (Secrets do GitHub). Nada de regra é alterado aqui.
"""
import argparse
import asyncio
import json
import os
import sys
import traceback
from pathlib import Path

from . import ajustes, config, db, http, mensagens
from .canais import telegram
from .fontes import mercadolivre as ml, shopee
from .motor import canal_permitido, dentro_do_horario, motor


def log(msg: str):
    print(config.ocultar(msg), flush=True)


def aplicar_ajustes(arquivo: str | None):
    """Regras = padrões do projeto + config/ajustes.json (mesmas chaves da aba Configurações)."""
    novos = {}
    if arquivo and Path(arquivo).exists():
        novos = json.loads(Path(arquivo).read_text(encoding="utf-8") or "{}")
    novos["robo_ligado"] = True  # na nuvem, o agendamento ativo É o "ligado"
    if os.environ.get("ML_LINK_CONFIRMADO", "").strip().lower() in ("1", "true", "sim"):
        novos["ml_link_confirmado"] = True
    ajustes.salvar(novos)


async def conectar_ml():
    """Conexão única com o Mercado Livre: troca o código de autorização (ML_CODE) por tokens."""
    code = os.environ.get("ML_CODE", "").strip()
    if not code:
        return
    if "code=" in code:
        code = code.split("code=", 1)[1].split("&", 1)[0]
    if not ml.configurado():
        log("ML_CODE informado, mas ML_CLIENT_ID/ML_CLIENT_SECRET não estão nos Secrets.")
        return
    try:
        await ml.trocar_codigo(code)
        log("Mercado Livre conectado com sucesso.")
    except Exception as e:
        log(f"Falha ao conectar o Mercado Livre: {e}")


async def garantir_canal() -> dict | None:
    """Destino único: seu chat privado do Telegram (TELEGRAM_CHAT_ID ou detectado após você mandar /start)."""
    if not telegram.configurado():
        log("TELEGRAM_BOT_TOKEN ausente: nada será enviado.")
        return None
    chat = config.get("TELEGRAM_CHAT_ID") or (db.kv_get("chat_privado") or "")
    if not chat:
        try:
            chats = await telegram.chats_privados()
        except Exception as e:
            log(f"Não consegui consultar o Telegram: {e}")
            chats = []
        if len(chats) == 1:
            chat = chats[0]["chat_id"]
            log("Chat privado detectado automaticamente.")
        elif len(chats) > 1:
            log("Mais de uma pessoa falou com o bot: defina TELEGRAM_CHAT_ID nos Secrets.")
        else:
            log("Envie qualquer mensagem (ex.: /start) ao seu bot no Telegram para ele te encontrar.")
    if not chat:
        return None
    db.kv_set("chat_privado", str(chat))
    canal = db.one("SELECT * FROM canais WHERE tipo='telegram' AND destino=?", (str(chat),))
    if not canal:
        db.execute("INSERT INTO canais(tipo,nome,destino,campanha) VALUES('telegram','Meu Telegram privado',?,'nuvem')",
                   (str(chat),))
        canal = db.one("SELECT * FROM canais WHERE tipo='telegram' AND destino=?", (str(chat),))
    return canal


async def pesquisar() -> dict:
    aj = ajustes.todos()
    res = {}
    fontes = [("shopee", aj["shopee_ativo"] and shopee.configurado()),
              ("mercadolivre", aj["ml_ativo"] and ml.configurado() and ml.conectado())]
    for plat, pronto in fontes:
        if not pronto:
            res[plat] = "não configurado"
            continue
        try:
            tot = await motor.rodada(plat)
            res[plat] = tot
            db.kv_set("estado_motor", {**(db.kv_get("estado_motor", {}) or {}),
                                       plat: {"ultimo": db.agora(), "resultado": tot}})
        except Exception as e:
            res[plat] = f"erro: {e}"
            db.erro(plat, f"ciclo: {e!r}", traceback.format_exc())
    return res


async def enviar(max_envios: int) -> int:
    aj = ajustes.todos()
    if not dentro_do_horario(aj):
        log("Fora do horário de envio configurado: ofertas ficam na fila.")
        return 0
    enviados = 0
    for canal in db.query("SELECT * FROM canais WHERE ativo=1"):
        if not canal_permitido(canal, aj)[0]:
            continue
        limite = max_envios
        if aj["max_ofertas_dia"]:
            ja = db.scalar("SELECT COUNT(*) FROM publicacoes WHERE canal_id=? AND enviado_em>?",
                           (canal["id"], db.agora() - 86400))
            limite = min(limite, max(0, aj["max_ofertas_dia"] - ja))
        for item in db.query("""SELECT * FROM fila WHERE canal_id=? AND status='pendente' AND proxima_tentativa<=?
                                ORDER BY prioridade DESC, criado_em LIMIT ?""", (canal["id"], db.agora(), limite)):
            if await motor.publicar_item(item, canal):
                enviados += 1
                await asyncio.sleep(3)  # ritmo seguro para o Telegram
    motor.liberar_orfaos()
    return enviados


def exportar(pasta: str, dias: int = 7, limite: int = 120) -> int:
    """Gera achadinhos.json para a página do celular. Link de oferta = SOMENTE afiliado validado."""
    itens = db.query("""SELECT p.*, (SELECT link FROM links_afiliado l WHERE l.produto_id=p.id AND l.validado=1
                        ORDER BY l.criado_em DESC LIMIT 1) AS link_valido
                        FROM produtos p
                        WHERE p.status IN ('aprovado','na_fila','aguardando_aprovacao','publicado','descartado')
                          AND p.ultimo_visto > ?
                        ORDER BY (p.status='descartado'), p.ultima_publicacao IS NULL, p.ultima_publicacao DESC,
                                 p.pontuacao DESC LIMIT ?""", (db.agora() - dias * 86400, limite))
    saida = []
    for p in itens:
        extra = json.loads(p.get("extra") or "{}")
        link = p["link_valido"]
        precos = [h["preco"] for h in db.query(
            "SELECT preco FROM historico_precos WHERE produto_id=? ORDER BY data DESC LIMIT 30", (p["id"],))][::-1]
        saida.append({
            "id": p["id"], "plataforma": p["plataforma"], "titulo": p["titulo"], "imagem": p["imagem"],
            "loja": p["loja"], "oficial": p["reputacao_vendedor"] == "loja_oficial",
            "preco": p["preco"], "preco_max": extra.get("preco_max"),
            "preco_original": p["preco_original"] if p["preco_original_fonte"] in ("plataforma", "historico") else None,
            "preco_original_fonte": p["preco_original_fonte"], "desconto_pct": p["desconto_pct"],
            "avaliacao": p["avaliacao"], "num_avaliacoes": p["num_avaliacoes"], "vendas": p["vendas"],
            "comissao_pct": p["comissao_pct"], "comissao_valor": p["comissao_valor"], "comissao_status": p["comissao_status"],
            "pontuacao": p["pontuacao"], "status": p["status"], "motivo": p["motivo"] if p["status"] == "descartado" else None,
            "primeiro_visto": p["primeiro_visto"], "enviado_em": p["ultima_publicacao"],
            "link_afiliado": link,
            "texto_whatsapp": mensagens.whatsapp({**p, **extra}, link, semente=p["id"]) if link else None,
            "precos": precos,
        })
    dia = db.agora() - 86400
    resumo = {
        "gerado_em": db.agora(),
        "aprovados_24h": db.scalar("""SELECT COUNT(*) FROM produtos WHERE status IN ('aprovado','na_fila','aguardando_aprovacao','publicado')
                                      AND ultimo_visto>?""", (dia,)),
        "enviados_24h": db.scalar("SELECT COUNT(*) FROM publicacoes WHERE enviado_em>?", (dia,)),
        "comissao_potencial_24h": round(db.scalar("""SELECT SUM(comissao_valor) FROM publicacoes WHERE enviado_em>?
                                                     AND comissao_status<>'desconhecida'""", (dia,)), 2),
        "motor": db.kv_get("estado_motor", {}),
    }
    Path(pasta).mkdir(parents=True, exist_ok=True)
    Path(pasta, "achadinhos.json").write_text(json.dumps({"resumo": resumo, "itens": saida}, ensure_ascii=False),
                                              encoding="utf-8")
    return len(saida)


async def principal(args) -> int:
    db.conectar()
    aplicar_ajustes(args.ajustes)
    await conectar_ml()
    canal = await garantir_canal()
    res = await pesquisar()
    log(f"Pesquisa: {json.dumps(res, ensure_ascii=False)}")
    n = await enviar(args.max_envios) if canal else 0
    log(f"Enviados ao Telegram privado: {n}")
    total = exportar(args.saida)
    log(f"Página atualizada com {total} produto(s).")
    for e in db.query("SELECT modulo, mensagem FROM erros WHERE data > ? ORDER BY data DESC LIMIT 10", (db.agora() - 1800,)):
        log(f"[erro] {e['modulo']}: {e['mensagem']}")
    await http.fechar()
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Uma rodada do robô (versão nuvem).")
    ap.add_argument("--saida", default="site", help="pasta onde gravar achadinhos.json")
    ap.add_argument("--ajustes", default="config/ajustes.json", help="arquivo JSON com as regras (opcional)")
    ap.add_argument("--max-envios", type=int, default=int(os.environ.get("MAX_ENVIOS_POR_CICLO", "8")))
    return asyncio.run(principal(ap.parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
