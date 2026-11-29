"""Ajustes operacionais editáveis no painel (guardados no banco, não são segredos)."""
from . import db

PADRAO = {
    "robo_ligado": False,
    # Modo assistente pessoal: envia SOMENTE para o seu chat privado no Telegram e prepara o conteúdo
    # para você compartilhar manualmente no WhatsApp. Nunca publica direto em grupos.
    # Desligue para voltar ao modo de publicação em grupos/canais (funcionalidade original).
    "modo_assistente": True,
    # MODO VITRINE (temporário): envia achadinhos ao seu Telegram privado SEM link de afiliado.
    # Usa só o link original do produto (ou nenhum). Ignora comissão nos filtros/pontuação.
    # A estrutura de afiliados continua intacta: desligue este modo para voltar a monetizar.
    "modo_vitrine": True,
    "categorias_ativas": [],          # vazio = todas (ver motor.TERMOS)
    "max_ofertas_dia": 0,             # por canal; 0 = sem limite
    "incluir_descricao": True,
    "shopee_ativo": True,
    "ml_ativo": True,
    "modo": "automatico",            # "automatico" | "manual" (aprovação manual)
    # filtros
    "comissao_min_pct": 0.0,          # % mínima (só aplicada quando a comissão é conhecida)
    "comissao_min_valor": 0.0,        # R$ mínimo por venda (idem)
    "comissao_desconhecida": "permitir",  # "permitir" | "bloquear"
    "desconto_min_pct": 15.0,
    "avaliacao_min": 4.3,
    "preco_min": 10.0,
    "preco_max": 3000.0,
    "pontuacao_min": 55.0,
    "vendas_min": 0,
    # republicação
    "dias_sem_repetir": 7,
    "republicar_se_cair_pct": 5.0,    # republica antes do prazo se o preço cair X% abaixo do último publicado
    # frequência
    "pesquisa_intervalo_min": 20,     # minutos (adaptativo entre min/2 e min*3)
    "paginas_por_consulta": 2,
    "publicacao_intervalo_min_seg": 180,   # menor intervalo entre posts num mesmo canal
    "publicacao_intervalo_max_seg": 1800,  # maior intervalo quando há pouca oferta
    "horario_inicio": 7,
    "horario_fim": 23,
    "fuso_horario": "America/Sao_Paulo",
    # Mercado Livre: comissão por categoria (tabela oficial do programa, preenchida pelo usuário).
    # Ex.: {"MLB1051": 8, "MLB1574": 12}. Vazio => comissão desconhecida.
    "ml_tabela_comissao": {},
    "ml_link_confirmado": False,      # usuário confirmou que o formato de link com sua etiqueta credita cliques
    # termos de pesquisa (além das categorias e tendências descobertas automaticamente)
    "termos_extras": [],
    "telegram_chat_alertas": "",      # chat_id que recebe alertas de erro (opcional)
    "termos_bloqueados": ["réplica", "replica", "usado", "recondicionado", "+18"],
}


def todos() -> dict:
    salvo = db.kv_get("ajustes", {}) or {}
    return {**PADRAO, **{k: v for k, v in salvo.items() if k in PADRAO}}


def get(chave):
    return todos()[chave]


def salvar(novos: dict) -> dict:
    atual = todos()
    for k, v in novos.items():
        if k not in PADRAO:
            continue
        tipo = type(PADRAO[k])
        try:
            if tipo is bool:
                v = v if isinstance(v, bool) else str(v).lower() in ("1", "true", "sim", "on")
            elif tipo in (int, float):
                v = tipo(float(v))
            elif tipo is list and isinstance(v, str):
                v = [t.strip() for t in v.split(",") if t.strip()]
            elif tipo is dict and not isinstance(v, dict):
                continue
        except (TypeError, ValueError):
            continue
        atual[k] = v
    db.kv_set("ajustes", atual)
    return atual
