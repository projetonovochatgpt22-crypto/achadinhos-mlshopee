"""Motor autônomo: garimpo contínuo (Shopee e ML em paralelo), fila inteligente, publicação e manutenção.
Um único processo, tarefas asyncio leves — sem IA, sem serviços pagos."""
import asyncio
import json
import logging
import random
import traceback
from datetime import datetime, timedelta, timezone

from . import ajustes, analise, db, links, mensagens
from .canais import telegram, whatsapp
from .canais.base import CanalErro
from .fontes import mercadolivre as ml, shopee

log = logging.getLogger("robo")

TERMOS = {
    "Eletrônicos": ["fone bluetooth", "caixa de som bluetooth", "smartwatch", "power bank", "câmera wifi", "lâmpada inteligente"],
    "Celulares": ["capinha celular", "carregador turbo", "cabo usb c", "suporte celular", "película celular", "carregador sem fio"],
    "Casa": ["organizador", "luminária led", "fita led", "cortina blackout", "jogo de cama", "tapete"],
    "Cozinha": ["air fryer", "panela antiaderente", "pote hermético", "garrafa térmica", "mixer", "utensílios de cozinha"],
    "Beleza": ["skincare", "perfume", "escova secadora", "secador de cabelo", "maquiagem", "protetor solar"],
    "Moda": ["tênis", "relógio", "bolsa feminina", "óculos de sol", "mochila", "camiseta"],
    "Ferramentas": ["parafusadeira", "jogo de ferramentas", "furadeira", "trena laser", "kit chaves"],
    "Infantil": ["brinquedo educativo", "blocos de montar", "mochila infantil", "roupa bebê"],
    "Utilidades": ["mop", "aspirador portátil", "umidificador", "balança digital", "escova elétrica"],
    "Virais": ["achadinhos", "mini processador", "projetor portátil", "ring light", "garrafa motivacional"],
    "Esportes": ["garrafa academia", "tapete yoga", "elástico exercício", "bicicleta acessórios"],
    "Games": ["controle sem fio", "headset gamer", "mouse gamer", "teclado mecânico"],
}
# Categorias oficiais do ML correspondentes a cada grupo (usadas quando o grupo está ativo)
CATEGORIAS_ML = {
    "Eletrônicos": ["MLB1000", "MLB1648"], "Celulares": ["MLB1051"], "Casa": ["MLB1574"],
    "Cozinha": ["MLB5726"], "Beleza": ["MLB1246"], "Moda": ["MLB1430"], "Ferramentas": ["MLB263532"],
    "Infantil": ["MLB1384", "MLB1132"], "Utilidades": ["MLB5726"], "Virais": [],
    "Esportes": ["MLB1276"], "Games": ["MLB1144"],
}


def canal_permitido(canal: dict, aj: dict) -> tuple[bool, str | None]:
    """No modo assistente só o chat PRIVADO do Telegram recebe envios (IDs positivos = usuários).
    Grupos/canais (IDs negativos ou @nome) e a API paga do WhatsApp ficam bloqueados."""
    if not (aj.get("modo_assistente") or aj.get("modo_vitrine")):
        return True, None
    if canal["tipo"] != "telegram":
        return False, "modo assistente: envio automático ao WhatsApp desativado (use a aba Compartilhar)"
    destino = str(canal["destino"]).strip()
    if not destino.isdigit():
        return False, "modo assistente: só chat privado do Telegram (grupos/canais bloqueados)"
    return True, None
CONSULTAS_POR_RODADA = 6


def fuso():
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(ajustes.get("fuso_horario"))
    except Exception:
        return timezone(timedelta(hours=-3))


def dentro_do_horario(aj) -> bool:
    h = datetime.now(fuso()).hour
    ini, fim = int(aj["horario_inicio"]), int(aj["horario_fim"])
    return ini <= h < fim if ini < fim else (h >= ini or h < fim)


def segundos_restantes_janela(aj) -> int:
    agora = datetime.now(fuso())
    fim = agora.replace(hour=int(aj["horario_fim"]) % 24, minute=0, second=0, microsecond=0)
    if fim <= agora:
        fim += timedelta(days=1)
    return max(600, int((fim - agora).total_seconds()))


def estado(plataforma=None, **kw):
    e = db.kv_get("estado_motor", {}) or {}
    if plataforma:
        e.setdefault(plataforma, {}).update(kw)
        db.kv_set("estado_motor", e)
    return e


class Motor:
    def __init__(self):
        self.tarefas = []
        self.acordar = {"shopee": asyncio.Event(), "mercadolivre": asyncio.Event()}

    # ---------------- consultas dinâmicas ----------------
    def consultas(self, plataforma: str) -> list:
        aj = ajustes.todos()
        ativas = [c for c in aj["categorias_ativas"] if c in TERMOS] or list(TERMOS)
        todas = len(ativas) == len(TERMOS)
        tend = (db.kv_get("tendencias", {}) or {}).get("termos", []) if (todas or "Virais" in ativas) else []
        termos = [t for g in ativas for t in TERMOS[g]] + list(aj["termos_extras"]) + tend[:40]
        if plataforma == "shopee":
            # listas gerais (maior comissão / mais vendidos) só quando todas as categorias estão ativas
            base = [("lista", shopee.LIST_MAIOR_COMISSAO, shopee.SORT_COMISSAO),
                    ("lista", shopee.LIST_MAIS_VENDIDOS, shopee.SORT_MAIS_VENDIDOS)] if todas else []
            for t in termos:
                base.append(("termo", t, shopee.SORT_COMISSAO))
                base.append(("termo", t, shopee.SORT_MAIS_VENDIDOS))
            return base
        cats = list(dict.fromkeys(c for g in ativas for c in CATEGORIAS_ML.get(g, [])))
        base = [("categoria", c) for c in cats]
        base += [("termo", t) for t in termos]
        return base

    def proximas(self, plataforma: str) -> list:
        todas = self.consultas(plataforma)
        cur = int((estado().get(plataforma) or {}).get("cursor", 0)) % max(1, len(todas))
        sel = (todas[cur:] + todas[:cur])[:CONSULTAS_POR_RODADA]
        estado(plataforma, cursor=(cur + CONSULTAS_POR_RODADA) % max(1, len(todas)))
        return sel

    # ---------------- garimpo ----------------
    async def rodada(self, plataforma: str) -> dict:
        aj = ajustes.todos()
        tot = {"encontrados": 0, "novos": 0, "aprovados": 0}
        for c in self.proximas(plataforma):
            ini = db.agora()
            enc = nov = apr = 0
            erro = None
            try:
                for pag in range(int(aj["paginas_por_consulta"])):
                    if plataforma == "shopee":
                        if c[0] == "lista":
                            ofertas, mais = await shopee.buscar_ofertas(list_type=c[1], sort=c[2], pagina=pag + 1)
                        else:
                            ofertas, mais = await shopee.buscar_ofertas(keyword=c[1], sort=c[2], pagina=pag + 1)
                    else:
                        ofertas = await ml.buscar(q=c[1] if c[0] == "termo" else None,
                                                  categoria=c[1] if c[0] == "categoria" else None, offset=pag * 50)
                        mais = len(ofertas) == 50
                    for o in ofertas:
                        enc += 1
                        r = analise.registrar(o, aj)
                        quase = (r["motivo"] or "").startswith("pontuação")  # reprovado só pela nota
                        if (r["aprovado"] or quase) and plataforma == "mercadolivre" and o.get("avaliacao") is None:
                            await ml.enriquecer(o)
                            r = analise.registrar(o, aj)
                        nov += r["novo"]
                        if r["aprovado"]:
                            apr += 1
                            self.enfileirar(r["id"], aj)
                    if not mais:
                        break
            except (shopee.ShopeeErro, ml.MLErro) as e:
                erro = str(e)
                db.erro(plataforma, f"consulta {c}: {e}")
            except Exception as e:
                erro = repr(e)
                db.erro(plataforma, f"consulta {c}: {e!r}", traceback.format_exc())
            db.execute("INSERT INTO pesquisas(plataforma,consulta,inicio,fim,encontrados,novos,aprovados,erro) VALUES(?,?,?,?,?,?,?,?)",
                       (plataforma, json.dumps(c, ensure_ascii=False), ini, db.agora(), enc, nov, apr, erro))
            tot["encontrados"] += enc
            tot["novos"] += nov
            tot["aprovados"] += apr
            if erro and ("não configurad" in erro or "não conectado" in erro):
                break
        return tot

    def intervalo_garimpo(self, plataforma, aprovados) -> int:
        base = float(ajustes.get("pesquisa_intervalo_min")) * 60
        if aprovados >= 10:
            fator = 0.5      # muitas oportunidades -> pesquisa mais
        elif aprovados == 0:
            fator = min(3.0, float((estado().get(plataforma) or {}).get("fator", 1)) * 1.5)
        else:
            fator = 1.0
        estado(plataforma, fator=fator)
        return int(max(120, base * fator))

    async def loop_garimpo(self, plataforma: str):
        mod = shopee if plataforma == "shopee" else ml
        chave_ativo = "shopee_ativo" if plataforma == "shopee" else "ml_ativo"
        await asyncio.sleep(random.uniform(1, 5))
        while True:
            espera = 60
            aj = ajustes.todos()
            pronto = mod.configurado() and (plataforma == "shopee" or ml.conectado())
            if aj["robo_ligado"] and aj[chave_ativo] and pronto:
                estado(plataforma, rodando=True, inicio=db.agora())
                try:
                    tot = await self.rodada(plataforma)
                    espera = self.intervalo_garimpo(plataforma, tot["aprovados"])
                    estado(plataforma, rodando=False, ultimo=db.agora(), resultado=tot, proxima=db.agora() + espera)
                except Exception as e:
                    db.erro(plataforma, f"rodada falhou: {e!r}", traceback.format_exc())
                    estado(plataforma, rodando=False)
                    espera = 300
            else:
                estado(plataforma, rodando=False, proxima=None,
                       pausa="desligado" if not (aj["robo_ligado"] and aj[chave_ativo]) else "credenciais pendentes")
            self.acordar[plataforma].clear()
            try:
                await asyncio.wait_for(self.acordar[plataforma].wait(), timeout=espera)
            except asyncio.TimeoutError:
                pass

    # ---------------- fila ----------------
    @staticmethod
    def prioridade(p: dict) -> float:
        if ajustes.get("modo_vitrine"):  # sem afiliado, comissão não pesa na fila
            return round(p.get("pontuacao") or 0, 2)
        return round((p.get("pontuacao") or 0) + min(p.get("comissao_valor") or 0, 50) * 0.6, 2)

    def enfileirar(self, produto_id: int, aj=None, forcar=False):
        aj = aj or ajustes.todos()
        p = db.one("SELECT * FROM produtos WHERE id=?", (produto_id,))
        if not p:
            return 0
        if aj["modo"] == "manual" and not forcar:
            db.execute("UPDATE produtos SET status='aguardando_aprovacao' WHERE id=?", (produto_id,))
            return 0
        n = 0
        for c in db.query("SELECT * FROM canais WHERE ativo=1"):
            if p["plataforma"] not in (c["plataformas"] or "") or not canal_permitido(c, aj)[0]:
                continue
            ja = db.one("SELECT id FROM fila WHERE produto_id=? AND canal_id=? AND status='pendente'", (produto_id, c["id"]))
            if not ja:
                db.execute("INSERT INTO fila(produto_id,canal_id,prioridade,criado_em) VALUES(?,?,?,?)",
                           (produto_id, c["id"], self.prioridade(p), db.agora()))
                n += 1
        if n or db.one("SELECT id FROM fila WHERE produto_id=? AND status='pendente'", (produto_id,)):
            db.execute("UPDATE produtos SET status='na_fila' WHERE id=?", (produto_id,))
        return n

    def intervalo_canal(self, canal, aj) -> int:
        pend = db.scalar("SELECT COUNT(*) FROM fila WHERE canal_id=? AND status='pendente'", (canal["id"],))
        mn = max(int(aj["publicacao_intervalo_min_seg"]), int(canal.get("intervalo_seg") or 0), 20)
        mx = max(mn, int(aj["publicacao_intervalo_max_seg"]))
        if not pend:
            return mn
        return int(min(mx, max(mn, segundos_restantes_janela(aj) / pend)))

    async def revalidar(self, p: dict) -> dict | None:
        """Confere preço/estoque/validade antes de publicar (dados com mais de 30 min)."""
        if db.agora() - (p["atualizado_em"] or 0) < 1800:
            return p
        try:
            if p["plataforma"] == "shopee":
                novo = await shopee.consultar_item(p["item_id"])
            else:
                det = (await ml.detalhes([p["item_id"]])).get(p["item_id"])
                novo = None
                if det:
                    novo = {**{k: p.get(k) for k in analise.CAMPOS}, "plataforma": p["plataforma"], "item_id": p["item_id"]}
                    orig = det.get("original_price")
                    novo.update(preco=det.get("price"), estoque=det.get("available_quantity"),
                                status_item=det.get("status"), condicao=det.get("condition"),
                                preco_original=orig if orig and orig > det.get("price", 0) else None)
                    novo["preco_original_fonte"] = "plataforma" if novo["preco_original"] else None
                    novo["desconto_pct"] = round((orig - det["price"]) / orig * 100, 1) if novo["preco_original"] else 0
                    if novo.get("comissao_pct") is not None:
                        novo["comissao_valor"] = round(novo["preco"] * novo["comissao_pct"] / 100, 2)
            if not novo:
                db.execute("UPDATE produtos SET status='expirado', motivo='não encontrado na revalidação' WHERE id=?", (p["id"],))
                return None
            r = analise.registrar(novo)
            if not r["qualificado"]:
                return None
            return db.one("SELECT * FROM produtos WHERE id=?", (p["id"],))
        except Exception as e:
            db.erro("revalidacao", f"{p['plataforma']} {p['item_id']}: {e!r}")
            return p if db.agora() - (p["atualizado_em"] or 0) < 6 * 3600 else None

    @staticmethod
    async def completar_descricao(p: dict):
        """Descrição oficial do anúncio (ML). A Shopee não fornece descrição na API: a mensagem usa só
        dados verificados (avaliação, vendas, loja, frete). Nada é inventado."""
        if not ajustes.get("incluir_descricao") or p.get("descricao") is not None or p["plataforma"] != "mercadolivre":
            return
        try:
            p["descricao"] = await ml.descricao(p["item_id"])
        except Exception:
            p["descricao"] = ""
        extra = json.loads(db.scalar("SELECT extra FROM produtos WHERE id=?", (p["id"],), "{}") or "{}")
        extra["descricao"] = p["descricao"]
        db.execute("UPDATE produtos SET extra=? WHERE id=?", (json.dumps(extra, ensure_ascii=False), p["id"]))

    @staticmethod
    async def completar_loja(p: dict):
        """ML: a busca pode não trazer o nome da loja; consulta o apelido público do vendedor (1 chamada)."""
        if p.get("loja") or p["plataforma"] != "mercadolivre" or not p.get("seller_id"):
            return
        nome = await ml.nome_loja(p["seller_id"])
        if nome:
            p["loja"] = nome
            db.execute("UPDATE produtos SET loja=? WHERE id=?", (nome, p["id"]))

    async def publicar_item(self, item: dict, canal: dict) -> bool:
        p = db.one("SELECT * FROM produtos WHERE id=?", (item["produto_id"],))
        if not p:
            db.execute("UPDATE fila SET status='cancelado', erro='produto removido' WHERE id=?", (item["id"],))
            return False
        if p["status"] != "na_fila":
            db.execute("UPDATE fila SET status='cancelado', erro=? WHERE id=?", (f"produto agora: {p['status']}", item["id"]))
            return False
        p = await self.revalidar(p)
        if not p:
            db.execute("UPDATE fila SET status='cancelado', erro='não passou na revalidação' WHERE id=?", (item["id"],))
            return False
        p.update(json.loads(p.get("extra") or "{}"))
        try:
            link = await links.para_envio(p, canal)
        except links.LinkErro as e:
            db.execute("UPDATE fila SET status='bloqueado', erro=? WHERE id=?", (str(e), item["id"]))
            db.execute("UPDATE produtos SET link_status='nao_confirmado', motivo=? WHERE id=?", (str(e), p["id"]))
            db.erro("links", f"publicação bloqueada ({p['plataforma']} {p['item_id']}): {e}")
            return False
        permitido, motivo = canal_permitido(canal, ajustes.todos())
        if not permitido:  # dupla checagem: nada vai para grupo no modo assistente
            db.execute("UPDATE fila SET status='cancelado', erro=? WHERE id=?", (motivo, item["id"]))
            return False
        vitrine = ajustes.get("modo_vitrine")
        if vitrine:
            await self.completar_loja(p)
            msg = mensagens.gerar_vitrine(p, link, semente=p["id"] * 31 + canal["id"])
            botoes = mensagens.botoes_vitrine(p, link)
        else:
            await self.completar_descricao(p)
            msg = mensagens.gerar(p, link, semente=p["id"] * 31 + canal["id"])
            botoes = mensagens.botoes(p, link)
        try:
            if canal["tipo"] == "telegram":
                id_ext = await telegram.enviar(canal["destino"], msg, p.get("imagem"), botoes=botoes)
            else:
                id_ext = await whatsapp.enviar(canal["destino"], p["titulo"], mensagens.brl(p["preco"]), link, p.get("imagem"))
        except CanalErro as e:
            t = item["tentativas"] + 1
            final = not e.repetir or t >= 5
            db.execute("UPDATE fila SET tentativas=?, proxima_tentativa=?, status=?, erro=? WHERE id=?",
                       (t, db.agora() + max(e.espera, 60 * 2 ** t), "falhou" if final else "pendente", str(e), item["id"]))
            db.erro(canal["tipo"], f"envio falhou (canal {canal['nome']}): {e}")
            return False
        agora = db.agora()
        db.execute("UPDATE fila SET status='enviado', erro=NULL WHERE id=?", (item["id"],))
        db.execute("""INSERT INTO publicacoes(produto_id,canal_id,plataforma,titulo,preco,comissao_valor,comissao_status,link,mensagem,id_externo,enviado_em)
                      VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                   (p["id"], canal["id"], p["plataforma"], p["titulo"], p["preco"], p["comissao_valor"], p["comissao_status"], link, msg, id_ext, agora))
        resta = db.scalar("SELECT COUNT(*) FROM fila WHERE produto_id=? AND status='pendente'", (p["id"],))
        db.execute("UPDATE produtos SET status=?, ultima_publicacao=?, preco_ultima_publicacao=? WHERE id=?",
                   ("na_fila" if resta else "publicado", agora, p["preco"], p["id"]))
        db.execute("UPDATE canais SET ultimo_envio=? WHERE id=?", (agora, canal["id"]))
        return True

    @staticmethod
    def liberar_orfaos():
        """Produto 'na_fila' sem item pendente (falhou/cancelado) volta a ficar elegível."""
        db.execute("""UPDATE produtos SET status=CASE WHEN ultima_publicacao IS NOT NULL THEN 'publicado' ELSE 'descartado' END,
                      motivo=COALESCE(motivo,'fila encerrada sem envio')
                      WHERE status='na_fila' AND id NOT IN (SELECT produto_id FROM fila WHERE status='pendente')""")

    async def loop_publicador(self):
        while True:
            await asyncio.sleep(5)
            try:
                aj = ajustes.todos()
                db.execute("UPDATE fila SET status='cancelado', erro='expirou na fila (48h)' WHERE status='pendente' AND criado_em < ?",
                           (db.agora() - 48 * 3600,))
                self.liberar_orfaos()
                if not aj["robo_ligado"] or not dentro_do_horario(aj):
                    continue
                for canal in db.query("SELECT * FROM canais WHERE ativo=1"):
                    if db.agora() - (canal["ultimo_envio"] or 0) < self.intervalo_canal(canal, aj):
                        continue
                    if canal["tipo"] == "whatsapp" and not whatsapp.configurado():
                        continue
                    if not canal_permitido(canal, aj)[0]:
                        continue
                    if aj["max_ofertas_dia"] and db.scalar(
                            "SELECT COUNT(*) FROM publicacoes WHERE canal_id=? AND enviado_em>?",
                            (canal["id"], db.agora() - 86400)) >= aj["max_ofertas_dia"]:
                        continue
                    item = db.one("""SELECT * FROM fila WHERE canal_id=? AND status='pendente' AND proxima_tentativa<=?
                                     ORDER BY prioridade DESC, criado_em LIMIT 1""", (canal["id"], db.agora()))
                    if item:
                        await self.publicar_item(item, canal)
            except Exception as e:
                db.erro("publicador", repr(e), traceback.format_exc())
                await asyncio.sleep(30)

    # ---------------- manutenção / monitoramento ----------------
    async def saude(self) -> dict:
        res = {}
        verificacoes = {
            "shopee": (shopee.configurado, shopee.testar_conexao),
            "mercadolivre": (lambda: ml.configurado() and ml.conectado(), ml.testar_conexao),
            "telegram": (telegram.configurado, telegram.testar),
            "whatsapp": (whatsapp.configurado, whatsapp.testar),
        }
        for nome, (cfg, teste) in verificacoes.items():
            if not cfg():
                res[nome] = {"ok": False, "detalhe": "não configurado", "em": db.agora()}
                continue
            try:
                res[nome] = {**await teste(), "em": db.agora()}
            except Exception as e:
                res[nome] = {"ok": False, "detalhe": str(e)[:300], "em": db.agora()}
        db.kv_set("saude", res)
        return res

    async def alertar(self):
        chat = ajustes.get("telegram_chat_alertas")
        n = db.scalar("SELECT COUNT(*) FROM erros WHERE data > ?", (db.agora() - 3600,))
        ultimo = db.kv_get("ultimo_alerta", 0)
        if chat and n >= 10 and db.agora() - ultimo > 3 * 3600 and telegram.configurado():
            try:
                await telegram.chamar("sendMessage", {"chat_id": chat, "text": f"⚠️ Robô de Achadinhos: {n} erros na última hora. Veja o painel."})
                db.kv_set("ultimo_alerta", db.agora())
            except Exception:
                pass

    async def loop_manutencao(self):
        await asyncio.sleep(10)
        ciclo = 0
        while True:
            try:
                await self.saude()
                await self.alertar()
                if ciclo % 12 == 0:  # ~6h
                    if ml.configurado() and ml.conectado():
                        termos = (await ml.tendencias())[:30]
                        if termos:
                            db.kv_set("tendencias", {"termos": termos, "em": db.agora()})
                    if shopee.configurado():
                        try:
                            await shopee.sincronizar_conversoes()
                        except Exception as e:
                            db.erro("comissoes", f"relatório de conversões Shopee: {e}")
                if ciclo % 48 == 0:
                    db.limpar_antigos()
            except Exception as e:
                db.erro("manutencao", repr(e), traceback.format_exc())
            ciclo += 1
            await asyncio.sleep(1800)

    def iniciar(self):
        self.tarefas = [asyncio.create_task(self.loop_garimpo("shopee")),
                        asyncio.create_task(self.loop_garimpo("mercadolivre")),
                        asyncio.create_task(self.loop_publicador()),
                        asyncio.create_task(self.loop_manutencao())]

    async def parar(self):
        for t in self.tarefas:
            t.cancel()
        await asyncio.gather(*self.tarefas, return_exceptions=True)


motor = Motor()
