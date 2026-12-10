"""Painel administrativo (FastAPI + página única). Também hospeda o motor no mesmo processo."""
import base64
import json
import logging
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

from . import ajustes, config, db, http, links, mensagens
from .canais import telegram, whatsapp
from .fontes import mercadolivre as ml, shopee
from .motor import motor

config.carregar()
log = logging.getLogger("robo")
PAGINA = Path(__file__).parent / "web" / "index.html"


@asynccontextmanager
async def ciclo(app):
    db.conectar()
    motor.iniciar()
    yield
    await motor.parar()
    await http.fechar()


app = FastAPI(title="Robô de Achadinhos", lifespan=ciclo, docs_url=None, redoc_url=None)


_falhas: dict[str, list[float]] = {}
MAX_FALHAS, JANELA_FALHAS = 10, 900  # 10 senhas erradas em 15 min -> bloqueio temporário do IP


def _ip(request: Request) -> str:
    # atrás de proxy (Railway/Caddy) o IP real vem no X-Forwarded-For
    return (request.headers.get("x-forwarded-for", "").split(",")[0].strip()
            or (request.client.host if request.client else "?"))


@app.middleware("http")
async def autenticacao(request: Request, call_next):
    if request.url.path == "/saude":
        return await call_next(request)
    # Proteção contra CSRF: ações (não-GET) só da própria origem do painel
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origem = request.headers.get("origin")
        if origem and origem.split("://", 1)[-1] != request.headers.get("x-forwarded-host", request.headers.get("host", "")):
            return JSONResponse({"erro": "origem não permitida"}, status_code=403)
    senha = config.get("PAINEL_SENHA")
    if senha:
        ip = _ip(request)
        agora = time.time()
        recentes = [t for t in _falhas.get(ip, []) if agora - t < JANELA_FALHAS]
        _falhas[ip] = recentes
        if len(recentes) >= MAX_FALHAS:
            return JSONResponse({"erro": "muitas tentativas; aguarde 15 minutos"}, status_code=429)
        cab = request.headers.get("authorization", "")
        ok = False
        if cab.lower().startswith("basic "):
            try:
                _, _, dada = base64.b64decode(cab[6:]).decode("utf-8").partition(":")
                ok = secrets.compare_digest(dada.encode("utf-8"), senha.encode("utf-8"))
            except Exception:
                ok = False
            if not ok:
                recentes.append(agora)
        if not ok:
            return JSONResponse({"erro": "autenticação necessária"}, status_code=401,
                                headers={"WWW-Authenticate": 'Basic realm="Robo", charset="UTF-8"'})
    response = await call_next(request)
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/saude")
def saude_publica():
    """Verificação de vida para Docker/plataformas (sem dados sensíveis, sem senha)."""
    db.scalar("SELECT 1")
    return {"ok": True}


@app.get("/api/backup")
def backup():
    """Cópia consistente do banco para download (migração/backup pelo celular)."""
    import sqlite3
    from starlette.background import BackgroundTask
    destino = config.DADOS / "backup-robo.db"
    destino.unlink(missing_ok=True)
    dst = sqlite3.connect(destino)
    try:
        db.conectar().backup(dst)
    finally:
        dst.close()
    return FileResponse(destino, filename=f"robo-backup-{db.agora()}.db", media_type="application/octet-stream",
                        background=BackgroundTask(lambda: destino.unlink(missing_ok=True)))


@app.get("/")
def pagina():
    return FileResponse(PAGINA)


# ---------------- status / dashboard ----------------
@app.get("/api/status")
def status():
    c = lambda sql, p=(): db.scalar(sql, p)
    hoje = db.agora() - 86400
    por_plat = {}
    for pl in ("shopee", "mercadolivre"):
        por_plat[pl] = {
            "encontrados": c("SELECT COUNT(*) FROM produtos WHERE plataforma=?", (pl,)),
            "aprovados": c("SELECT COUNT(*) FROM produtos WHERE plataforma=? AND status IN ('aprovado','na_fila','aguardando_aprovacao','publicado')", (pl,)),
            "descartados": c("SELECT COUNT(*) FROM produtos WHERE plataforma=? AND status='descartado'", (pl,)),
            "publicados_24h": c("SELECT COUNT(*) FROM publicacoes WHERE plataforma=? AND enviado_em>?", (pl, hoje)),
        }
    aj = ajustes.todos()
    return {
        "ligado": aj["robo_ligado"], "modo": aj["modo"], "modo_assistente": aj["modo_assistente"],
        "shopee_ativo": aj["shopee_ativo"], "ml_ativo": aj["ml_ativo"],
        "conexoes": {"shopee": shopee.configurado(), "mercadolivre": ml.configurado() and ml.conectado(),
                     "ml_link": bool(config.get("ML_AFILIADO_MATT_WORD") and aj["ml_link_confirmado"]),
                     "telegram": telegram.configurado(), "whatsapp": whatsapp.configurado()},
        "saude": db.kv_get("saude", {}), "motor": db.kv_get("estado_motor", {}),
        "totais": {
            "produtos": c("SELECT COUNT(*) FROM produtos"),
            "aprovados": c("SELECT COUNT(*) FROM produtos WHERE status IN ('aprovado','na_fila','aguardando_aprovacao','publicado')"),
            "descartados": c("SELECT COUNT(*) FROM produtos WHERE status='descartado'"),
            "na_fila": c("SELECT COUNT(*) FROM fila WHERE status='pendente'"),
            "aguardando_aprovacao": c("SELECT COUNT(*) FROM produtos WHERE status='aguardando_aprovacao'"),
            "publicacoes": c("SELECT COUNT(*) FROM publicacoes"),
            "publicacoes_24h": c("SELECT COUNT(*) FROM publicacoes WHERE enviado_em>?", (hoje,)),
            "erros_24h": c("SELECT COUNT(*) FROM erros WHERE data>?", (hoje,)),
            "comissao_potencial_fila": round(c("""SELECT SUM(p.comissao_valor) FROM fila f JOIN produtos p ON p.id=f.produto_id
                                                  WHERE f.status='pendente' AND p.comissao_status<>'desconhecida'"""), 2),
        },
        "plataformas": por_plat,
    }


@app.post("/api/robo")
async def robo(d: dict = Body(...)):
    novos = {k: d[k] for k in ("robo_ligado", "shopee_ativo", "ml_ativo", "modo", "modo_assistente") if k in d}
    aj = ajustes.salvar(novos)
    for ev in motor.acordar.values():
        ev.set()
    return aj


@app.post("/api/garimpar/{plataforma}")
def garimpar(plataforma: str):
    if plataforma not in motor.acordar:
        raise HTTPException(404)
    motor.acordar[plataforma].set()
    return {"ok": True}


# ---------------- ajustes e credenciais ----------------
@app.get("/api/ajustes")
def get_ajustes():
    return ajustes.todos()


@app.post("/api/ajustes")
def post_ajustes(d: dict = Body(...)):
    return ajustes.salvar(d)


@app.get("/api/categorias")
def categorias():
    from .motor import TERMOS
    return list(TERMOS)


@app.get("/api/credenciais")
def get_cred():
    return {"valores": config.visao_publica(), "ml_conectado": ml.conectado(),
            "ml_url_autorizacao": ml.url_autorizacao() if ml.configurado() and config.get("ML_REDIRECT_URI") else None}


@app.post("/api/credenciais")
def post_cred(d: dict = Body(...)):
    try:
        config.salvar(d)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return get_cred()


@app.post("/api/testar/{servico}")
async def testar(servico: str, d: dict = Body(default={})):
    try:
        if servico == "shopee":
            return await shopee.testar_conexao()
        if servico == "mercadolivre":
            return await ml.testar_conexao()
        if servico == "telegram":
            return await telegram.testar(d.get("chat_id"))
        if servico == "whatsapp":
            return await whatsapp.testar()
        if servico == "saude":
            return await motor.saude()
    except Exception as e:
        return {"ok": False, "detalhe": str(e)[:400]}
    raise HTTPException(404)


@app.post("/api/link-teste")
async def link_teste(d: dict = Body(...)):
    """Converte um link real de produto em link de afiliado (teste ponta a ponta da conta)."""
    url = (d.get("url") or "").strip()
    try:
        if "shopee" in url:
            link = await shopee.gerar_link(url, ["teste", "painel"])
            return {"ok": await shopee.validar_link(link), "link": link}
        if "mercadolivre" in url or "mercadolibre" in url:
            link = ml.montar_link(url)
            return {"ok": ml.link_valido(link), "link": link,
                    "detalhe": "Abra o link logado na sua conta e confira na Central de Afiliados se o clique foi registrado; depois marque 'formato confirmado'."}
    except Exception as e:
        return {"ok": False, "detalhe": str(e)[:400]}
    return {"ok": False, "detalhe": "URL não reconhecida"}


@app.get("/api/ml/autorizar")
def ml_autorizar():
    if not ml.configurado() or not config.get("ML_REDIRECT_URI"):
        raise HTTPException(400, "Configure ML_CLIENT_ID, ML_CLIENT_SECRET e ML_REDIRECT_URI primeiro")
    return RedirectResponse(ml.url_autorizacao())


@app.get("/api/ml/callback")
async def ml_callback(code: str = ""):
    try:
        await ml.trocar_codigo(code)
    except Exception as e:
        db.erro("mercadolivre", f"OAuth: {e}")
        return RedirectResponse("/#contas?ml=erro")
    return RedirectResponse("/#contas?ml=ok")


@app.post("/api/ml/codigo")
async def ml_codigo(d: dict = Body(...)):
    code = (d.get("code") or "").strip()
    if "code=" in code:  # aceita a URL inteira de retorno colada
        code = code.split("code=", 1)[1].split("&", 1)[0]
    try:
        await ml.trocar_codigo(code)
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "detalhe": str(e)[:400]}


@app.post("/api/ml/desconectar")
def ml_desconectar():
    db.execute("DELETE FROM kv WHERE chave='ml_token'")
    return {"ok": True}


# ---------------- canais ----------------
@app.get("/api/canais")
def canais():
    return db.query("SELECT * FROM canais ORDER BY id")


@app.post("/api/canais")
def salvar_canal(d: dict = Body(...)):
    tipo = d.get("tipo")
    if tipo not in ("telegram", "whatsapp") or not str(d.get("destino", "")).strip():
        raise HTTPException(400, "tipo e destino obrigatórios")
    campos = (d.get("nome") or d["destino"], str(d["destino"]).strip(), int(bool(d.get("ativo", True))),
              (d.get("campanha") or "").strip(), int(d.get("intervalo_seg") or 0),
              d.get("plataformas") or "shopee,mercadolivre")
    if not d.get("id"):  # mesmo chat/grupo já cadastrado -> atualiza em vez de duplicar
        existente = db.one("SELECT id FROM canais WHERE tipo=? AND destino=?", (tipo, campos[1]))
        if existente:
            d["id"] = existente["id"]
    if d.get("id"):
        db.execute("UPDATE canais SET nome=?,destino=?,ativo=?,campanha=?,intervalo_seg=?,plataformas=? WHERE id=?", (*campos, int(d["id"])))
    else:
        db.execute("INSERT INTO canais(tipo,nome,destino,ativo,campanha,intervalo_seg,plataformas) VALUES(?,?,?,?,?,?,?)", (tipo, *campos))
    # ofertas já aprovadas entram na fila do canal novo/alterado
    for p in db.query("SELECT id FROM produtos WHERE status IN ('aprovado','na_fila') AND ultimo_visto > ?", (db.agora() - 86400,)):
        motor.enfileirar(p["id"])
    return canais()


@app.delete("/api/canais/{cid}")
def apagar_canal(cid: int):
    db.execute("DELETE FROM canais WHERE id=?", (cid,))
    db.execute("UPDATE fila SET status='cancelado', erro='canal removido' WHERE canal_id=? AND status='pendente'", (cid,))
    return canais()


# ---------------- produtos / fila / histórico ----------------
@app.get("/api/produtos")
def produtos(status: str = "", plataforma: str = "", q: str = "", limite: int = 100):
    sql, p = "SELECT * FROM produtos WHERE 1=1", []
    if status:
        sql += " AND status=?"; p.append(status)
    if plataforma:
        sql += " AND plataforma=?"; p.append(plataforma)
    if q:
        sql += " AND titulo LIKE ?"; p.append(f"%{q}%")
    sql += " ORDER BY atualizado_em DESC, pontuacao DESC LIMIT ?"
    p.append(min(limite, 500))
    return db.query(sql, p)


# ---------------- Achadinhos (visão para celular; somente leitura, mesmas regras do motor) ----------------
FILTROS_ACHADINHOS = {
    "aprovados": "p.status IN ('aprovado','na_fila','aguardando_aprovacao','publicado')",
    "enviados": "p.ultima_publicacao IS NOT NULL",
    "fila": "p.status IN ('na_fila','aguardando_aprovacao')",
    "descartados": "p.status = 'descartado'",
    "todos": "1=1",
}


@app.get("/api/achadinhos")
def achadinhos(filtro: str = "aprovados", plataforma: str = "", q: str = "", limite: int = 30, offset: int = 0):
    """Produtos reais já analisados pelo motor. O link exibido como 'oferta' é SEMPRE o de afiliado
    validado; sem ele o card mostra 'aguardando link' (nada é enviado ao Telegram sem link validado)."""
    sql = f"""SELECT p.id, p.plataforma, p.titulo, p.imagem, p.loja, p.preco, p.preco_original, p.preco_original_fonte,
              p.desconto_pct, p.comissao_pct, p.comissao_valor, p.comissao_status, p.vendas, p.avaliacao,
              p.pontuacao, p.status, p.motivo, p.link_original, p.primeiro_visto, p.ultimo_visto, p.ultima_publicacao,
              (SELECT link FROM links_afiliado l WHERE l.produto_id=p.id AND l.validado=1 ORDER BY l.criado_em DESC LIMIT 1) AS link_afiliado,
              (SELECT COUNT(*) FROM publicacoes pu WHERE pu.produto_id=p.id) AS envios,
              (SELECT MAX(data) FROM compartilhamentos c WHERE c.produto_id=p.id) AS compartilhado_em
              FROM produtos p WHERE {FILTROS_ACHADINHOS.get(filtro, FILTROS_ACHADINHOS['aprovados'])}"""
    params: list = []
    if plataforma:
        sql += " AND p.plataforma=?"; params.append(plataforma)
    if q:
        sql += " AND p.titulo LIKE ?"; params.append(f"%{q}%")
    ordem = "p.ultima_publicacao DESC" if filtro == "enviados" else "p.ultimo_visto DESC, p.pontuacao DESC"
    sql += f" ORDER BY {ordem} LIMIT ? OFFSET ?"
    params += [min(max(limite, 1), 100), max(offset, 0)]
    return db.query(sql, params)


@app.get("/api/produtos/{pid}/detalhe")
def detalhe(pid: int):
    """Histórico do produto: preços observados, envios ao Telegram e compartilhamentos."""
    if not db.one("SELECT id FROM produtos WHERE id=?", (pid,)):
        raise HTTPException(404)
    return {
        "precos": db.query("SELECT preco, data FROM historico_precos WHERE produto_id=? ORDER BY data DESC LIMIT 60", (pid,)),
        "envios": db.query("""SELECT pu.enviado_em, pu.preco, c.nome AS canal FROM publicacoes pu
                              LEFT JOIN canais c ON c.id=pu.canal_id WHERE pu.produto_id=? ORDER BY pu.enviado_em DESC""", (pid,)),
        "compartilhamentos": db.query("SELECT meio, data FROM compartilhamentos WHERE produto_id=? ORDER BY data DESC", (pid,)),
    }


@app.get("/api/produtos/{pid}/historico")
def historico(pid: int):
    return db.query("SELECT preco, preco_original, data FROM historico_precos WHERE produto_id=? ORDER BY data", (pid,))


@app.post("/api/produtos/{pid}/aprovar")
def aprovar(pid: int):
    db.execute("UPDATE produtos SET status='aprovado', motivo='aprovado manualmente' WHERE id=?", (pid,))
    n = motor.enfileirar(pid, forcar=True)
    return {"ok": True, "enfileirados": n}


@app.post("/api/produtos/{pid}/descartar")
def descartar(pid: int):
    db.execute("UPDATE produtos SET status='descartado', motivo='descartado manualmente' WHERE id=?", (pid,))
    db.execute("UPDATE fila SET status='cancelado', erro='descartado manualmente' WHERE produto_id=? AND status='pendente'", (pid,))
    return {"ok": True}


@app.get("/api/fila")
def fila(status: str = "pendente"):
    return db.query("""SELECT f.*, p.titulo, p.plataforma, p.preco, p.desconto_pct, p.comissao_pct, p.comissao_valor,
                       p.comissao_status, p.pontuacao, p.imagem, c.nome AS canal FROM fila f
                       JOIN produtos p ON p.id=f.produto_id LEFT JOIN canais c ON c.id=f.canal_id
                       WHERE f.status=? ORDER BY f.prioridade DESC LIMIT 300""", (status,))


@app.post("/api/fila/{fid}/reenviar")
def reenviar(fid: int):
    item = db.one("SELECT produto_id FROM fila WHERE id=?", (fid,))
    db.execute("UPDATE fila SET status='pendente', tentativas=0, proxima_tentativa=0, criado_em=? WHERE id=?", (db.agora(), fid))
    if item:
        links.invalidar(item["produto_id"])
        db.execute("UPDATE produtos SET status='na_fila' WHERE id=?", (item["produto_id"],))
    return {"ok": True}


@app.post("/api/fila/{fid}/cancelar")
def cancelar(fid: int):
    db.execute("UPDATE fila SET status='cancelado', erro='cancelado manualmente' WHERE id=?", (fid,))
    return {"ok": True}


@app.get("/api/publicacoes")
def publicacoes(limite: int = 200):
    return db.query("""SELECT pu.id, pu.plataforma, pu.titulo, pu.preco, pu.comissao_valor, pu.comissao_status, pu.link,
                       pu.enviado_em, c.nome AS canal FROM publicacoes pu LEFT JOIN canais c ON c.id=pu.canal_id
                       ORDER BY pu.enviado_em DESC LIMIT ?""", (min(limite, 1000),))


@app.get("/api/erros")
def erros(limite: int = 200):
    return db.query("SELECT * FROM erros ORDER BY data DESC LIMIT ?", (min(limite, 1000),))


@app.get("/api/pesquisas")
def pesquisas(limite: int = 100):
    return db.query("SELECT * FROM pesquisas ORDER BY inicio DESC LIMIT ?", (min(limite, 500),))


@app.get("/api/comissoes")
def comissoes():
    c = db.scalar
    return {
        "potencial_publicado_30d": round(c("""SELECT SUM(comissao_valor) FROM publicacoes WHERE comissao_status<>'desconhecida'
                                              AND enviado_em>?""", (db.agora() - 30 * 86400,)), 2),
        "por_status": db.query("""SELECT comissao_status, COUNT(*) n, ROUND(SUM(COALESCE(comissao_valor,0)),2) total
                                  FROM publicacoes GROUP BY comissao_status"""),
        "conversoes": db.query("""SELECT plataforma, status, COUNT(*) n, ROUND(SUM(COALESCE(comissao_estimada,0)),2) total
                                  FROM conversoes GROUP BY plataforma, status"""),
        "ultimas_conversoes": db.query("SELECT * FROM conversoes ORDER BY data_compra DESC LIMIT 50"),
        "obs": "Valores de publicações são POTENCIAIS por venda (taxa informada pela Shopee ou tabela ML configurada). "
               "Comissão real vem do relatório oficial de conversões (Shopee): 'pendente' = estimada, 'concluida' = pedido concluído. "
               "Mercado Livre não oferece relatório por API: consulte a Central de Afiliados.",
    }


@app.post("/api/comissoes/sincronizar")
async def sincronizar():
    try:
        return {"ok": True, "registros": await shopee.sincronizar_conversoes()}
    except Exception as e:
        return {"ok": False, "detalhe": str(e)[:400]}


# ---------------- modo assistente: compartilhamento manual (WhatsApp oficial wa.me / Web Share) ----------------
@app.get("/api/compartilhar")
def compartilhar(limite: int = 60):
    """Ofertas qualificadas recentes, as já enviadas ao Telegram primeiro, com histórico de compartilhamento."""
    return db.query("""SELECT p.id, p.plataforma, p.titulo, p.imagem, p.preco, p.preco_original, p.desconto_pct,
                       p.comissao_pct, p.comissao_valor, p.comissao_status, p.pontuacao, p.status, p.link_afiliado,
                       p.ultima_publicacao,
                       (SELECT MAX(data) FROM compartilhamentos c WHERE c.produto_id=p.id) AS compartilhado_em
                       FROM produtos p
                       WHERE p.status IN ('aprovado','na_fila','aguardando_aprovacao','publicado')
                         AND p.ultimo_visto > ?
                       ORDER BY (p.ultima_publicacao IS NULL), p.ultima_publicacao DESC, p.pontuacao DESC LIMIT ?""",
                    (db.agora() - 3 * 86400, min(limite, 200)))


@app.post("/api/produtos/{pid}/publicacao")
async def publicacao(pid: int):
    """Gera (ou reaproveita) o link de afiliado validado e a publicação pronta para o WhatsApp."""
    p = db.one("SELECT * FROM produtos WHERE id=?", (pid,))
    if not p:
        raise HTTPException(404)
    p.update(json.loads(p.get("extra") or "{}"))
    try:
        link = await links.obter(p, {"id": 0, "campanha": "whatsapp", "tipo": "whatsapp"})
    except links.LinkErro as e:
        return {"ok": False, "detalhe": str(e)}
    await motor.completar_descricao(p)
    texto = mensagens.whatsapp(p, link, semente=pid)
    return {"ok": True, "link": link, "texto": texto, "wa_url": mensagens.url_whatsapp(texto),
            "imagem": f"/api/produtos/{pid}/imagem" if p.get("imagem") else None}


@app.post("/api/produtos/{pid}/compartilhado")
def compartilhado(pid: int, d: dict = Body(default={})):
    meio = str(d.get("meio") or "whatsapp")[:20]
    link = db.scalar("SELECT link_afiliado FROM produtos WHERE id=?", (pid,), None)
    db.execute("INSERT INTO compartilhamentos(produto_id,meio,link,data) VALUES(?,?,?,?)", (pid, meio, link, db.agora()))
    return {"ok": True}


@app.get("/api/produtos/{pid}/imagem")
async def imagem(pid: int):
    """Repassa a imagem oficial do produto (mesma origem), para o celular compartilhar foto + texto."""
    from fastapi.responses import Response
    url = db.scalar("SELECT imagem FROM produtos WHERE id=?", (pid,), None)
    if not url or not str(url).startswith("https://"):
        raise HTTPException(404)
    try:
        r = await http.requisitar("GET", url, tentativas=2)
    except Exception:
        raise HTTPException(502)
    tipo = r.headers.get("content-type", "")
    if r.status_code != 200 or not tipo.startswith("image/") or len(r.content) > 5_000_000:
        raise HTTPException(502)
    return Response(r.content, media_type=tipo, headers={"Cache-Control": "private, max-age=3600"})


@app.get("/api/telegram/chats")
async def telegram_chats():
    """Descobre o seu chat privado: envie /start ao seu bot e chame esta rota."""
    try:
        return {"ok": True, "chats": await telegram.chats_privados()}
    except Exception as e:
        return {"ok": False, "detalhe": str(e)[:300], "chats": []}


@app.get("/api/custos")
def custos():
    return [
        {"servico": "Shopee Affiliate Open API", "uso": "pesquisa, comissão, links, conversões", "custo": "Gratuito",
         "limite": "Limite de requisições por conta (erro 10030); robô usa ~1 chamada/1,2 s", "ativo": shopee.configurado()},
        {"servico": "API Mercado Livre", "uso": "pesquisa, tendências, revalidação de preço", "custo": "Gratuito",
         "limite": "Cotas por aplicação; robô usa ~3 chamadas/s no máximo", "ativo": ml.configurado() and ml.conectado()},
        {"servico": "Telegram Bot API", "uso": "publicação", "custo": "Gratuito",
         "limite": "~20 mensagens/min por grupo; robô respeita intervalo mínimo e retry_after", "ativo": telegram.configurado()},
        {"servico": "WhatsApp Business Cloud API (Meta)", "uso": "publicação por modelo aprovado", "custo": "PAGO por mensagem de marketing (tabela Meta)",
         "limite": "Somente contatos com opt-in; limites de envio por número", "ativo": whatsapp.configurado()},
        {"servico": "Claude / IA", "uso": "nenhum em execução", "custo": "R$ 0 — o robô não chama IA", "limite": "-", "ativo": False},
        {"servico": "Hospedagem", "uso": "seu computador (local)", "custo": "R$ 0 (energia/internet próprias)",
         "limite": "PC precisa ficar ligado e online", "ativo": True},
    ]
