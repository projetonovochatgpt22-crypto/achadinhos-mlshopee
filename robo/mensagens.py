"""Gerador de mensagens comerciais por modelos (sem IA). Só usa dados confirmados do produto."""
import html
import random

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


def gerar(p: dict, link: str, semente=None, limite=1024) -> str:
    """Texto em HTML (Telegram). Preço anterior só aparece quando confirmado (plataforma ou histórico próprio)."""
    rnd = random.Random(semente if semente is not None else p.get("id"))
    titulo = html.escape((p.get("titulo") or "").strip())
    if len(titulo) > 140:
        titulo = titulo[:137].rsplit(" ", 1)[0] + "…"
    linhas = [f"<b>{rnd.choice(ABERTURAS)}</b>", "", f"{emoji(p.get('titulo'))} <b>{titulo}</b>", ""]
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
    linhas += ["", f"<b>{rnd.choice(CHAMADAS)}</b>", html.escape(link), "",
               f"<i>🏷️ {PLATAFORMA.get(p.get('plataforma'), '')} • #publi link de afiliado. Preço e disponibilidade sujeitos a alterações.</i>"]
    texto = "\n".join(linhas)
    if len(texto) > limite:  # legenda de foto no Telegram: 1024 caracteres
        texto = texto.replace(f"<b>{titulo}</b>", f"<b>{titulo[:60]}…</b>")
    return texto


def texto_simples(msg_html: str) -> str:
    """Versão sem HTML (WhatsApp)."""
    import re
    t = re.sub(r"</?(b)>", "*", msg_html)
    t = re.sub(r"</?(s)>", "~", t)
    t = re.sub(r"</?(i)>", "_", t)
    t = re.sub(r"</?code>", "", t)
    return html.unescape(t)
