"""Base SQLite : un seul fichier (data/trading.db), versionné dans le dépôt à chaque réveil."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS wakes (
    id TEXT PRIMARY KEY,                 -- ex. 2026-12-07T14:15Z
    started_at TEXT NOT NULL,
    finished_at TEXT,
    market_open INTEGER,
    equity TEXT,
    cash TEXT,
    benchmark_price TEXT,                -- prix du SPY au même moment
    decision_summary TEXT,               -- résumé de l'Arbitre (mémoire court terme)
    bull_report TEXT,
    bear_report TEXT
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    wake_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    qty TEXT,
    limit_price TEXT,
    intended_amount TEXT,
    order_value TEXT,
    thesis TEXT,
    status TEXT NOT NULL,   -- submitted, filled, partially_filled, canceled, expired_market,
                            -- rejected, pending_approval, approval_expired, refused, error
    reason TEXT,
    approval_code TEXT,
    client_order_id TEXT,
    alpaca_order_id TEXT,
    filled_qty TEXT,
    filled_avg_price TEXT
);

CREATE TABLE IF NOT EXISTS periodic_summaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period_type TEXT NOT NULL CHECK(period_type IN ('weekly', 'monthly', 'quarterly', 'annual')),
    period_key TEXT NOT NULL,          -- ex. 2026-W49, 2026-11, 2026-Q4, 2026
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    hard_metrics_json TEXT NOT NULL,   -- chiffres calculés par Python, jamais par l'IA
    qualitative_summary TEXT NOT NULL, -- synthèse rédigée par l'IA
    lessons_learned TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(period_type, period_key)
);

CREATE TABLE IF NOT EXISTS api_costs (   -- coût IA simulé, une ligne par agent et par réveil
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    wake_id TEXT NOT NULL,
    agent TEXT NOT NULL,                 -- orchestrateur, bull-analyst, bear-analyst, arbitre
    model TEXT,
    input_tokens INTEGER,
    cache_write_tokens INTEGER,
    cache_read_tokens INTEGER,
    output_tokens INTEGER,
    web_searches INTEGER,
    cost_usd TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS idea_results (  -- idées de Bull et Bear comparées à SPY (trading/ideas.py)
    wake_id TEXT NOT NULL,               -- réveil où l'idée a été proposée pour la première fois
    agent TEXT NOT NULL,                 -- bull, bear
    symbol TEXT NOT NULL,                -- MARCHÉ pour un avis sur le marché entier
    months INTEGER NOT NULL,             -- 1, 3, 6 ou 12
    move_pct REAL NOT NULL,              -- variation du titre
    gap_pts REAL NOT NULL,               -- écart à SPY
    PRIMARY KEY(wake_id, agent, symbol, months)
);

CREATE TABLE IF NOT EXISTS kv (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def connect(path=None) -> sqlite3.Connection:
    path = path or config.DB_PATH
    if str(path) != ":memory:":
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def kv_get(conn, key, default=None):
    row = conn.execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def kv_set(conn, key, value):
    conn.execute("INSERT INTO kv(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                 (key, str(value)))
    conn.commit()
