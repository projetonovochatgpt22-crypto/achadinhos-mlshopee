"""Gerador de mensagens comerciais por modelos (sem IA). Só usa dados confirmados do produto."""
import html
import random
from urllib.parse import quote

EMOJIS = [
    (("fone", "headset", "caixa de som", "earbud", "jbl"), "🎧"),
    (("celular", "smartphone", "iphone", "galaxy", "xiaomi", "capinha", "carregador", "cabo usb"), "📱"),
    (("notebook", "teclado", "mouse", "monitor", "ssd", "pendrive", "roteador"), "💻"),
    (("smartwatch", "relogio", "relógio"), "⌚"),
    (("panela", "airfryer", "air fryer", "liquidificador", "cozinha", "faca", "cafeteira", "pote"), "🍳"),
    (("perfume", "maquiagem", "batom", "skincare", "creme", "shampoo", "secador", "chapinha"), "💄"),
    (("tenis", "tênis", "camiseta", "vestido", "calça", "bolsa", "sapato", "moda"), "👟"),
    (("furadeira", "parafusadeira", "ferramenta", "chave", "alicate"), "🛠️"),
    (("bebe", "bebê", "infantil", "brinquedo", "criança", "lego"), "🧸"),
    (("luminaria", "luminária", "decoração", "tapete", "cortina", "organizador"), "🏠"),
]

ABERTURAS = ["🔥 ACHADINHO IMPERDÍVEL!", "⚡ OFERTA RELÂMPAGO!", "💥 PREÇO BAIXOU!", "🚨 ALERTA DE PROMOÇÃO!",
             "🛍️ ACHADO DO DIA!", "🤑 VALE A PENA CONFERIR!"]
CHAMADAS = ["🛒 CORRE APROVEITAR:", "👉 GARANTA O SEU:", "🛒 COMPRE AQUI:", "👉 VER OFERTA:", "🏃 APROVEITE ANTES QUE ACABE:"]
PLATAFORMA = {"shopee": "Shopee", "mercadolivre": "Mercado Livre"}


def brl(v: float) -> str:
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def emoji(titulo: str) -> str:
    t = (titulo or "").lower()
    for chaves, e in EMOJIS:
        if any(c in t for c in chaves):
            return e
    return "🛍️"


def gerar(p: dict, link: str, semente=None, limite=1024, com_descricao=True) -> str:
    """Texto em HTML (Telegram). Preço anterior só aparece quando confirmado (plataforma ou histórico próprio)."""
    rnd = random.Random(semente if semente is not None else p.get("id"))
    titulo = html.escape((p.get("titulo") or "").strip())
    if len(titulo) > 140:
        titulo = titulo[:137].rsplit(" ", 1)[0] + "…"
    linhas = [f"<b>{rnd.choice(ABERTURAS)}</b>", "", f"{emoji(p.get('titulo'))} <b>{titulo}</b>"]
    descr = html.escape((p.get("descricao") or "").strip()) if com_descricao else ""
    if descr:
        linhas.append(f"<i>{descr}</i>")
    linhas.append("")
    preco, orig = p.get("preco"), p.get("preco_original")
    desc = p.get("desconto_pct") or 0
    variacao = (p.get("preco_max") or 0) > (preco or 0) * 1.01
    if orig and desc >= 1 and p.get("preco_original_fonte") == "plataforma":
        linhas.append(f"💰 De: <s>{brl(orig)}</s>")
    elif orig and desc >= 1 and p.get("preco_original_fonte") == "historico":
        linhas.append(f"💰 Preço médio recente: <s>{brl(orig)}</s>")
    linhas.append(f"🔥 {'A partir de' if variacao else 'Por apenas'}: <b>{brl(preco)}</b>")
    if orig and desc >= 1:
        linhas.append(f"📉 <b>{desc:.0f}% OFF</b>")
    if p.get("frete_gratis"):
        linhas.append("🚚 Frete grátis")
    if p.get("cupom"):
        linhas.append(f"🎟️ Cupom: <code>{html.escape(p['cupom'])}</code>")
    if p.get("avaliacao") and p["avaliacao"] >= 4:
        linhas.append(f"⭐ {p['avaliacao']:.1f}" + (f" ({p['num_avaliacoes']} avaliações)" if p.get("num_avaliacoes") else ""))
    if p.get("vendas") and p["vendas"] >= 50:
        linhas.append(f"📦 +{p['vendas']} vendidos")
    if p.get("reputacao_vendedor") == "loja_oficial":
        linhas.append("🏪 Loja oficial")
    linhas += ["", f"<b>{rnd.choice(CHAMADAS)}</b>", html.escape(link), "",
               f"<i>🏷️ {PLATAFORMA.get(p.get('plataforma'), '')} • #publi link de afiliado. Preço e disponibilidade sujeitos a alterações.</i>"]
    texto = "\n".join(linhas)
    if len(texto) > limite and descr:  # legenda de foto no Telegram: 1024 caracteres -> tira a descrição primeiro
        return gerar(p, link, semente, limite, com_descricao=False)
    if len(texto) > limite:
        texto = texto.replace(f"<b>{titulo}</b>", f"<b>{titulo[:60]}…</b>")
    return texto


def _precos(p: dict) -> list[str]:
    """Preço atual; preço anterior e % OFF só quando verificáveis (plataforma ou histórico próprio)."""
    linhas = []
    preco, orig = p.get("preco"), p.get("preco_original")
    desc = p.get("desconto_pct") or 0
    fonte = p.get("preco_original_fonte")
    variacao = (p.get("preco_max") or 0) > (preco or 0) * 1.01
    verificavel = bool(orig and desc >= 1 and fonte in ("plataforma", "historico"))
    if verificavel:
        linhas.append(f"💰 {'De' if fonte == 'plataforma' else 'Preço médio recente'}: <s>{brl(orig)}</s>")
    linhas.append(f"🔥 {'A partir de' if variacao else 'Por'}: <b>{brl(preco)}</b>")
    if verificavel:
        linhas.append(f"📉 <b>{desc:.0f}% OFF</b>")
    return linhas


def gerar_vitrine(p: dict, link: str | None = None, semente=None, limite=1024) -> str:
    """MODO VITRINE: achadinho para o seu Telegram privado, sem link de afiliado.
    Só dados vindos das APIs; campos ausentes são omitidos (nada é inventado)."""
    rnd = random.Random(semente if semente is not None else p.get("id"))
    titulo = html.escape((p.get("titulo") or "").strip())
    if len(titulo) > 140:
        titulo = titulo[:137].rsplit(" ", 1)[0] + "…"
    linhas = [f"<b>{rnd.choice(ABERTURAS)}</b>", "", f"{emoji(p.get('titulo'))} <b>{titulo}</b>", ""]
    linhas += _precos(p)
    if p.get("frete_gratis"):
        linhas.append("🚚 Frete grátis")
    if p.get("avaliacao"):
        n = p.get("num_avaliacoes")
        linhas.append(f"⭐ {p['avaliacao']:.1f}" + (f" ({n} avaliações)" if n else ""))
    if p.get("vendas"):
        linhas.append(f"📦 {p['vendas']} vendidos")
    if p.get("loja"):
        oficial = " (loja oficial)" if p.get("reputacao_vendedor") == "loja_oficial" else ""
        linhas.append(f"🏪 Loja: {html.escape(str(p['loja']))}{oficial}")
    linhas.append(f"🛍️ Plataforma: {PLATAFORMA.get(p.get('plataforma'), p.get('plataforma') or '')}")
    if link:
        linhas += ["", f"🔗 {html.escape(link)}"]
    linhas += ["", "<i>Preço e disponibilidade sujeitos a alterações.</i>"]
    texto = "\n".join(linhas)
    if len(texto) > limite:
        texto = texto.replace(f"<b>{titulo}</b>", f"<b>{titulo[:60]}…</b>")
    return texto


def botoes_vitrine(p: dict, link: str | None) -> list:
    """Botões da vitrine: compartilhar manualmente no WhatsApp (você escolhe o destino) e ver produto."""
    linhas = [[{"text": "📲 Compartilhar no WhatsApp", "url": url_whatsapp(texto_simples(gerar_vitrine(p, link)))}]]
    if link:
        linhas.append([{"text": "🛒 Ver produto", "url": link}, {"text": "📋 Copiar link", "copy_text": {"text": link[:256]}}])
    return linhas


def whatsapp(p: dict, link: str, semente=None) -> str:
    """Texto pronto para colar no WhatsApp (formatação *negrito* ~riscado~ _itálico_)."""
    return texto_simples(gerar(p, link, semente, limite=4000))


def url_whatsapp(texto: str, limite=1900) -> str:
    """Link oficial de compartilhamento (wa.me): abre o WhatsApp para VOCÊ escolher o grupo/contato."""
    linhas = texto.split("\n")
    opcionais = ("⭐", "📦", "🏪", "🚚", "_")  # destaques/descrição: saem primeiro; link e aviso #publi ficam
    while len(quote("\n".join(linhas))) > limite:
        idx = next((i for i, l in enumerate(linhas) if l.startswith(opcionais) and "#publi" not in l), None)
        if idx is None:
            break
        linhas.pop(idx)
    return "https://wa.me/?text=" + quote("\n".join(linhas))


def botoes(p: dict, link: str) -> list:
    """Teclado do Telegram: compartilhar no WhatsApp, abrir oferta, copiar link."""
    curto = texto_simples(gerar(p, link, semente=p.get("id"), com_descricao=False))
    return [[{"text": "📲 Compartilhar no WhatsApp", "url": url_whatsapp(curto)}],
            [{"text": "🛒 Abrir oferta", "url": link}, {"text": "📋 Copiar link", "copy_text": {"text": link[:256]}}]]


def texto_simples(msg_html: str) -> str:
    """Versão sem HTML (WhatsApp)."""
    import re
    t = re.sub(r"</?(b)>", "*", msg_html)
    t = re.sub(r"</?(s)>", "~", t)
    t = re.sub(r"</?(i)>", "_", t)
    t = re.sub(r"</?code>", "", t)
    return html.unescape(t)
