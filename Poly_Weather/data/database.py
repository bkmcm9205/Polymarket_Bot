"""
SQLite database for the Poly_Weather bot.
Strategy-aware schema with trades, signals, forecasts, and PnL data.
"""
import sqlite3
import os
import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

DB_PATH = os.path.join(os.path.dirname(__file__), '..', 'weather_bot.db')


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_database():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.executescript("""
        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            strategy TEXT NOT NULL,
            condition_id TEXT NOT NULL,
            token_id TEXT NOT NULL,
            question TEXT,
            side TEXT NOT NULL,
            direction TEXT NOT NULL,
            price REAL NOT NULL,
            size REAL NOT NULL,
            cost_usdc REAL NOT NULL,
            order_id TEXT,
            status TEXT DEFAULT 'open',
            entry_time TEXT NOT NULL,
            exit_time TEXT,
            exit_price REAL,
            pnl REAL,
            weather_type TEXT,
            location TEXT,
            resolution_source TEXT,
            model_probability REAL,
            forecast_confidence REAL,
            resolution_confidence REAL,
            edge REAL,
            notes TEXT
        );

        CREATE TABLE IF NOT EXISTS signals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            strategy TEXT NOT NULL,
            condition_id TEXT NOT NULL,
            question TEXT,
            market_price REAL,
            estimated_probability REAL,
            edge REAL,
            confidence REAL,
            action TEXT,
            timestamp TEXT NOT NULL,
            details TEXT
        );

        CREATE TABLE IF NOT EXISTS forecasts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            condition_id TEXT NOT NULL,
            source TEXT NOT NULL,
            model TEXT,
            variable TEXT,
            location TEXT,
            target_date TEXT,
            forecast_value REAL,
            probability REAL,
            confidence REAL,
            ensemble_spread REAL,
            queried_at TEXT NOT NULL,
            details TEXT
        );

        CREATE TABLE IF NOT EXISTS pnl_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            total_balance REAL,
            insurance_deployed REAL,
            value_deployed REAL,
            insurance_pnl_today REAL,
            value_pnl_today REAL,
            insurance_pnl_total REAL,
            value_pnl_total REAL,
            insurance_win_rate REAL,
            value_win_rate REAL,
            insurance_bets_today INTEGER DEFAULT 0,
            value_bets_today INTEGER DEFAULT 0,
            peak_balance REAL,
            drawdown REAL
        );

        CREATE TABLE IF NOT EXISTS bot_state (
            key TEXT PRIMARY KEY,
            value TEXT,
            updated_at TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_trades_strategy ON trades(strategy);
        CREATE INDEX IF NOT EXISTS idx_trades_status ON trades(status);
        CREATE INDEX IF NOT EXISTS idx_trades_condition ON trades(condition_id);
        CREATE INDEX IF NOT EXISTS idx_signals_strategy ON signals(strategy);
        CREATE INDEX IF NOT EXISTS idx_forecasts_condition ON forecasts(condition_id);
    """)

    conn.commit()
    conn.close()
    logger.info(f"Database initialized at {DB_PATH}")


def set_bot_state(key: str, value: str):
    conn = get_connection()
    conn.execute(
        "INSERT OR REPLACE INTO bot_state (key, value, updated_at) VALUES (?, ?, ?)",
        (key, value, datetime.now(timezone.utc).isoformat()),
    )
    conn.commit()
    conn.close()


def get_bot_state(key: str) -> str | None:
    conn = get_connection()
    row = conn.execute("SELECT value FROM bot_state WHERE key = ?", (key,)).fetchone()
    conn.close()
    return row["value"] if row else None
