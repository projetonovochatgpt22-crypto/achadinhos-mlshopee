"""Análise de promoções, comissões e pontuação 0-100. Tudo por algoritmo — nenhuma IA envolvida."""
import json
import math
import re
import statistics
import unicodedata

from . import ajustes, db

CAMPOS = ["titulo", "imagem", "link_original", "categoria", "loja", "preco", "preco_original",
          "preco_original_fonte", "desconto_pct", "comissao_pct", "comissao_valor", "comissao_status",
          "vendas", "avaliacao", "num_avaliacoes", "reputacao_vendedor", "estoque", "frete_gratis",
          "cupom", "oferta_fim"]

REPUTACAO = {"loja_oficial": 5, "5_green": 5, "indicada": 4, "4_light_green": 3.5, "3_yellow": 2,
             "comum": 2, "2_orange": 0, "1_red": 0}
STOP = {"de", "da", "do", "com", "para", "e", "o", "a", "em", "kit", "novo", "original", "envio", "imediato"}


def chave_titulo(titulo: str) -> str:
    t = unicodedata.normalize("NFKD", (titulo or "").lower()).encode("ascii", "ignore").decode()
    palavras = [p for p in re.findall(r"[a-z0-9]+", t) if len(p) > 2 and p not in STOP]
    return " ".join(sorted(set(palavras[:10])))


def parecidos(a: str, b: str) -> float:
    """Similaridade entre duas chaves de título (0 a 1), pelas palavras em comum."""
    x, y = set(a.split()), set(b.split())
    return len(x & y) / len(x | y) if x and y else 0.0


SIMILARIDADE_REPETIDO = 0.6


def desconto_real(produto_id, preco, preco_orig_declarado):
    """Compara com o histórico próprio (60 dias). Retorna (desconto_efetivo, referencia, suspeita, motivo)."""
    hist = db.query("SELECT preco, data FROM historico_precos WHERE produto_id=? AND data > strftime('%s','now') - 60*86400",
                    (produto_id,)) if produto_id else []
    precos = [h["preco"] for h in hist if h["preco"]]
    dias = len({h["data"] // 86400 for h in hist})
    declarado = ((preco_orig_declarado - preco) / preco_orig_declarado * 100) if preco_orig_declarado and preco else 0.0
    if len(precos) < 3 or dias < 3:
        return max(declarado, 0.0), None, False, None
    ref = statistics.median(precos)
    real = (ref - preco) / ref * 100 if ref else 0.0
    suspeita = False
    motivo = None
    if declarado >= 20 and preco_orig_declarado > max(precos) * 1.10 and real < declarado / 2:
        suspeita = True
        motivo = f"preço 'De' (R$ {preco_orig_declarado:.2f}) acima de tudo que já foi visto (máx R$ {max(precos):.2f})"
    return max(min(declarado, real) if declarado else real, 0.0), ref, suspeita, motivo


def pontuar(p: dict, minimo_historico=None) -> float:
    desc = p.get("desconto_efetivo", p.get("desconto_pct") or 0) or 0
    s = min(desc, 70) / 70 * 25
    v = p.get("comissao_valor")
    s += 25 * min(1.0, math.log1p(v) / math.log1p(50)) if v is not None else 8
    pct = p.get("comissao_pct")
    s += min(pct, 20) / 20 * 10 if pct is not None else 3
    vendas = p.get("vendas")
    s += math.log10(vendas + 1) / 4 * 15 if vendas else (5 if vendas is None else 0)
    nota = p.get("avaliacao")
    s += max(0.0, min(1.0, (nota - 3.5) / 1.5)) * 10 if nota else 4
    s += REPUTACAO.get(p.get("reputacao_vendedor") or "", 2)
    preco = p.get("preco") or 0
    conv = 10 if 15 <= preco <= 250 else (7 if preco <= 600 else 4)
    if p.get("frete_gratis"):
        conv += 2
    if minimo_historico and preco <= minimo_historico:
        conv += 3
    s += min(conv, 10)
    return round(max(0.0, min(100.0, s)), 1)


def avaliar(p: dict, aj: dict) -> tuple[bool, str | None]:
    t = (p.get("titulo") or "").lower()
    for termo in aj["termos_bloqueados"]:
        if termo and termo.lower() in t:
            return False, f"termo bloqueado: {termo}"
    preco = p.get("preco")
    if not preco or preco < aj["preco_min"] or preco > aj["preco_max"]:
        return False, "preço fora da faixa"
    if p.get("estoque") == 0:
        return False, "sem estoque"
    if p.get("status_item") and p["status_item"] != "active":
        return False, "anúncio inativo"
    if p.get("condicao") and p["condicao"] != "new":
        return False, "produto não é novo"
    if p.get("oferta_fim") and p["oferta_fim"] < db.agora():
        return False, "oferta expirada"
    if p.get("suspeita"):
        return False, "promoção suspeita: " + (p.get("motivo_suspeita") or "")
    if p.get("avaliacao") is not None and p["avaliacao"] < aj["avaliacao_min"]:
        return False, f"avaliação {p['avaliacao']:.1f} abaixo do mínimo"
    if (p.get("desconto_efetivo") or 0) < aj["desconto_min_pct"]:
        return False, "desconto insuficiente"
    if p.get("comissao_status") == "desconhecida":
        if aj["comissao_desconhecida"] == "bloquear":
            return False, "comissão desconhecida"
    else:
        if (p.get("comissao_pct") or 0) < aj["comissao_min_pct"]:
            return False, "comissão % abaixo do mínimo"
        if (p.get("comissao_valor") or 0) < aj["comissao_min_valor"]:
            return False, "comissão R$ abaixo do mínimo"
    if p.get("vendas") is not None and p["vendas"] < aj["vendas_min"]:
        return False, "poucas vendas"
    if p["pontuacao"] < aj["pontuacao_min"]:
        return False, f"pontuação {p['pontuacao']} abaixo do mínimo"
    return True, None


def registrar(oferta: dict, aj: dict | None = None) -> dict:
    """Grava/atualiza o produto, histórico de preço, calcula desconto real, pontuação e status.
    Retorna o registro com 'novo' e 'aprovado'."""
    aj = aj or ajustes.todos()
    agora = db.agora()
    atual = db.one("SELECT * FROM produtos WHERE plataforma=? AND item_id=?", (oferta["plataforma"], oferta["item_id"]))
    pid = atual["id"] if atual else None
    efetivo, ref, suspeita, motivo_s = desconto_real(pid, oferta.get("preco"), oferta.get("preco_original"))
    oferta.update(desconto_efetivo=round(efetivo, 1), suspeita=suspeita, motivo_suspeita=motivo_s)
    if ref and efetivo and not oferta.get("preco_original"):
        # sem "De" da plataforma, mas histórico confirma queda de preço
        oferta["preco_original"] = round(ref, 2)
        oferta["preco_original_fonte"] = "historico"
        oferta["desconto_pct"] = round(efetivo, 1)
    min_hist = db.scalar("SELECT MIN(preco) FROM historico_precos WHERE produto_id=?", (pid,), None) if pid else None
    oferta["pontuacao"] = pontuar(oferta, min_hist)
    ok, motivo = avaliar(oferta, aj)

    status = "aprovado" if ok else "descartado"
    if ok and atual and atual["status"] in ("na_fila", "aguardando_aprovacao"):
        status = atual["status"]
    elif ok and atual and atual.get("ultima_publicacao"):
        recente = agora - atual["ultima_publicacao"] < aj["dias_sem_repetir"] * 86400
        melhorou = atual.get("preco_ultima_publicacao") and oferta["preco"] <= atual["preco_ultima_publicacao"] * (1 - aj["republicar_se_cair_pct"] / 100)
        if recente and not melhorou:
            status, motivo = "publicado", "já publicado recentemente sem melhora de preço"
    if ok and status == "aprovado":
        ch = chave_titulo(oferta["titulo"])
        janela = agora - max(2, int(aj["dias_sem_repetir"])) * 86400
        recentes = db.query("""SELECT chave_titulo FROM produtos WHERE id<>? AND chave_titulo IS NOT NULL AND
                               (status IN ('na_fila','aguardando_aprovacao') OR ultima_publicacao > ?)""",
                            (pid or 0, janela))
        dup = ch and any(r["chave_titulo"] == ch or parecidos(ch, r["chave_titulo"]) >= SIMILARIDADE_REPETIDO
                         for r in recentes)
        if dup:
            status, motivo = "descartado", "produto equivalente já na fila/publicado"

    extra = {k: oferta.get(k) for k in ("preco_max", "offer_link", "shop_id", "desconto_efetivo", "condicao", "descricao") if oferta.get(k) is not None}
    if atual and atual.get("extra"):  # preserva dados já obtidos (ex.: descrição) entre pesquisas
        extra = {**json.loads(atual["extra"]), **extra}
    vals = {k: oferta.get(k) for k in CAMPOS}
    vals.update(pontuacao=oferta["pontuacao"], status=status, motivo=motivo, ultimo_visto=agora, atualizado_em=agora,
                desconto_real_pct=oferta["desconto_efetivo"], extra=json.dumps(extra), chave_titulo=chave_titulo(oferta["titulo"]))
    if atual:
        sets = ",".join(f"{k}=?" for k in vals)
        db.execute(f"UPDATE produtos SET {sets} WHERE id=?", (*vals.values(), pid))
    else:
        vals.update(plataforma=oferta["plataforma"], item_id=oferta["item_id"], primeiro_visto=agora)
        cur = db.execute(f"INSERT INTO produtos({','.join(vals)}) VALUES({','.join('?' * len(vals))})", tuple(vals.values()))
        pid = cur.lastrowid
    ultimo = db.one("SELECT preco, data FROM historico_precos WHERE produto_id=? ORDER BY data DESC LIMIT 1", (pid,))
    if oferta.get("preco") and (not ultimo or ultimo["preco"] != oferta["preco"] or agora - ultimo["data"] > 6 * 3600):
        db.execute("INSERT INTO historico_precos VALUES(?,?,?,?)", (pid, oferta["preco"], oferta.get("preco_original"), agora))
    return {"id": pid, "novo": atual is None, "aprovado": status == "aprovado",
            "qualificado": status in ("aprovado", "na_fila", "aguardando_aprovacao"), "status": status, "motivo": motivo,
            "pontuacao": oferta["pontuacao"]}
