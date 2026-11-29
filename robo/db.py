"""Banco SQLite local (arquivo dados/robo.db). Persistente: reiniciar o robô não perde nada.

Para a nuvem, basta montar a pasta dados/ em um volume persistente.
"""
import json
import sqlite3
import threading
import time

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS produtos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  plataforma TEXT NOT NULL,
  item_id TEXT NOT NULL,
  titulo TEXT, imagem TEXT, link_original TEXT, categoria TEXT, loja TEXT,
  preco REAL, preco_original REAL, preco_original_fonte TEXT,
  desconto_pct REAL, desconto_real_pct REAL,
  comissao_pct REAL, comissao_valor REAL, comissao_status TEXT,
  vendas INTEGER, avaliacao REAL, num_avaliacoes INTEGER,
  reputacao_vendedor TEXT, estoque INTEGER, frete_gratis INTEGER, cupom TEXT,
  oferta_fim INTEGER,
  pontuacao REAL, status TEXT DEFAULT 'novo', motivo TEXT,
  link_afiliado TEXT, link_status TEXT,
  primeiro_visto INTEGER, ultimo_visto INTEGER, atualizado_em INTEGER,
  ultima_publicacao INTEGER, preco_ultima_publicacao REAL,
  extra TEXT, chave_titulo TEXT,
  UNIQUE(plataforma, item_id)
);
CREATE INDEX IF NOT EXISTS ix_prod_status ON produtos(status, pontuacao);
CREATE INDEX IF NOT EXISTS ix_prod_chave ON produtos(chave_titulo);
CREATE TABLE IF NOT EXISTS historico_precos (
  produto_id INTEGER, preco REAL, preco_original REAL, data INTEGER
);
CREATE INDEX IF NOT EXISTS ix_hist ON historico_precos(produto_id, data);
CREATE TABLE IF NOT EXISTS canais (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  tipo TEXT NOT NULL, nome TEXT, destino TEXT NOT NULL,
  ativo INTEGER DEFAULT 1, campanha TEXT, intervalo_seg INTEGER DEFAULT 300,
  plataformas TEXT DEFAULT 'shopee,mercadolivre',
  ultimo_envio INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS fila (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  produto_id INTEGER, canal_id INTEGER, prioridade REAL,
  status TEXT DEFAULT 'pendente', tentativas INTEGER DEFAULT 0,
  proxima_tentativa INTEGER DEFAULT 0, criado_em INTEGER, erro TEXT,
  UNIQUE(produto_id, canal_id, criado_em)
);
CREATE INDEX IF NOT EXISTS ix_fila ON fila(status, canal_id, prioridade);
CREATE TABLE IF NOT EXISTS links_afiliado (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  produto_id INTEGER, canal_id INTEGER, sub_id TEXT, link TEXT,
  metodo TEXT, validado INTEGER, criado_em INTEGER,
  UNIQUE(produto_id, sub_id)
);
CREATE TABLE IF NOT EXISTS publicacoes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  produto_id INTEGER, canal_id INTEGER, plataforma TEXT, titulo TEXT,
  preco REAL, comissao_valor REAL, comissao_status TEXT, link TEXT,
  mensagem TEXT, id_externo TEXT, enviado_em INTEGER
);
CREATE INDEX IF NOT EXISTS ix_pub ON publicacoes(enviado_em);
CREATE TABLE IF NOT EXISTS conversoes (
  chave TEXT PRIMARY KEY, plataforma TEXT, data_compra INTEGER,
  comissao_estimada REAL, comissao_bruta REAL, status TEXT, bruto TEXT,
  atualizado_em INTEGER
);
CREATE TABLE IF NOT EXISTS pesquisas (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  plataforma TEXT, consulta TEXT, inicio INTEGER, fim INTEGER,
  encontrados INTEGER, novos INTEGER, aprovados INTEGER, erro TEXT
);
CREATE TABLE IF NOT EXISTS erros (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  data INTEGER, modulo TEXT, mensagem TEXT, detalhe TEXT
);
CREATE TABLE IF NOT EXISTS compartilhamentos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  produto_id INTEGER, meio TEXT, link TEXT, data INTEGER
);
CREATE TABLE IF NOT EXISTS kv (chave TEXT PRIMARY KEY, valor TEXT);
"""

_conn = None
_lock = threading.RLock()


def agora() -> int:
    return int(time.time())


def conectar(caminho=None):
    global _conn
    with _lock:
        if _conn is None or caminho:
            caminho = str(caminho or config.DB_PATH)
            if caminho != ":memory:":
                config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
            _conn = sqlite3.connect(caminho, check_same_thread=False, isolation_level=None)
            _conn.row_factory = sqlite3.Row
            _conn.execute("PRAGMA journal_mode=WAL")
            _conn.execute("PRAGMA synchronous=NORMAL")
            _conn.executescript(SCHEMA)
        return _conn


def execute(sql, params=()):
    with _lock:
        return conectar().execute(sql, params)


def query(sql, params=()):
    with _lock:
        return [dict(r) for r in conectar().execute(sql, params).fetchall()]


def one(sql, params=()):
    with _lock:
        r = conectar().execute(sql, params).fetchone()
        return dict(r) if r else None


def scalar(sql, params=(), padrao=0):
    with _lock:
        r = conectar().execute(sql, params).fetchone()
        return r[0] if r and r[0] is not None else padrao


def kv_get(chave, padrao=None):
    r = one("SELECT valor FROM kv WHERE chave=?", (chave,))
    return json.loads(r["valor"]) if r else padrao


def kv_set(chave, valor):
    execute("INSERT INTO kv(chave,valor) VALUES(?,?) ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor",
            (chave, json.dumps(valor, ensure_ascii=False)))


def erro(modulo: str, mensagem: str, detalhe: str = ""):
    execute("INSERT INTO erros(data,modulo,mensagem,detalhe) VALUES(?,?,?,?)",
            (agora(), modulo, config.ocultar(mensagem)[:500], config.ocultar(detalhe)[:4000]))


def limpar_antigos(dias_hist=120, dias_erros=30):
    """Manutenção: evita crescimento infinito do arquivo."""
    lim = agora() - dias_hist * 86400
    execute("DELETE FROM historico_precos WHERE data < ?", (lim,))
    execute("DELETE FROM erros WHERE data < ?", (agora() - dias_erros * 86400,))
    execute("DELETE FROM pesquisas WHERE inicio < ?", (agora() - dias_erros * 86400,))
    execute("DELETE FROM fila WHERE status IN ('enviado','cancelado') AND criado_em < ?", (lim,))
