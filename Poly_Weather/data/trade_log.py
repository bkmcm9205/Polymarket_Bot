"""
Trade logging with strategy tagging (insurance/value).
"""
import logging
from datetime import datetime, timezone
from data.database import get_connection

logger = logging.getLogger(__name__)


def log_trade(
    strategy: str,
    condition_id: str,
    token_id: str,
    question: str,
    side: str,
    direction: str,
    price: float,
    size: float,
    cost_usdc: float,
    order_id: str = "",
    weather_type: str = "",
    location: str = "",
    resolution_source: str = "",
    model_probability: float = 0,
    forecast_confidence: float = 0,
    resolution_confidence: float = 0,
    edge: float = 0,
    notes: str = "",
) -> int:
    conn = get_connection()
    cursor = conn.execute(
        """INSERT INTO trades
           (strategy, condition_id, token_id, question, side, direction, price, size,
            cost_usdc, order_id, status, entry_time, weather_type, location,
            resolution_source, model_probability, forecast_confidence,
            resolution_confidence, edge, notes)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            strategy, condition_id, token_id, question, side, direction, price, size,
            cost_usdc, order_id, datetime.now(timezone.utc).isoformat(),
            weather_type, location, resolution_source, model_probability,
            forecast_confidence, resolution_confidence, edge, notes,
        ),
    )
    trade_id = cursor.lastrowid
    conn.commit()
    conn.close()
    logger.info(
        f"[{strategy}] Trade: {side} {direction} {size:.1f}@{price:.3f} "
        f"${cost_usdc:.2f} ({question[:50]})"
    )
    return trade_id


def close_trade(trade_id: int, exit_price: float, pnl: float):
    conn = get_connection()
    conn.execute(
        "UPDATE trades SET status='closed', exit_time=?, exit_price=?, pnl=? WHERE id=?",
        (datetime.now(timezone.utc).isoformat(), exit_price, pnl, trade_id),
    )
    conn.commit()
    conn.close()
    logger.info(f"Trade {trade_id} closed: exit={exit_price:.3f} pnl=${pnl:.2f}")


def get_open_trades(strategy: str | None = None) -> list[dict]:
    conn = get_connection()
    if strategy:
        rows = conn.execute(
            "SELECT * FROM trades WHERE status='open' AND strategy=? ORDER BY entry_time DESC",
            (strategy,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM trades WHERE status='open' ORDER BY entry_time DESC"
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_trades_by_condition(condition_id: str) -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM trades WHERE condition_id=? ORDER BY entry_time DESC",
        (condition_id,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_recent_trades(strategy: str, limit: int = 20) -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM trades WHERE strategy=? ORDER BY entry_time DESC LIMIT ?",
        (strategy, limit),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_consecutive_losses(strategy: str) -> int:
    conn = get_connection()
    rows = conn.execute(
        "SELECT pnl FROM trades WHERE strategy=? AND status='closed' ORDER BY exit_time DESC LIMIT 20",
        (strategy,),
    ).fetchall()
    conn.close()
    count = 0
    for r in rows:
        if r["pnl"] is not None and r["pnl"] < 0:
            count += 1
        else:
            break
    return count


def get_today_stats(strategy: str) -> dict:
    conn = get_connection()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    rows = conn.execute(
        "SELECT * FROM trades WHERE strategy=? AND entry_time LIKE ?",
        (strategy, f"{today}%"),
    ).fetchall()
    conn.close()

    trades = [dict(r) for r in rows]
    total_bets = len(trades)
    total_spend = sum(t["cost_usdc"] for t in trades)
    closed = [t for t in trades if t["status"] == "closed"]
    wins = sum(1 for t in closed if t["pnl"] and t["pnl"] > 0)
    losses = sum(1 for t in closed if t["pnl"] and t["pnl"] <= 0)
    pnl = sum(t["pnl"] for t in closed if t["pnl"])

    return {
        "total_bets": total_bets,
        "total_spend": total_spend,
        "wins": wins,
        "losses": losses,
        "pnl": pnl,
        "win_rate": wins / max(1, wins + losses),
    }


def get_strategy_win_rate(strategy: str, lookback: int = 100) -> float:
    conn = get_connection()
    rows = conn.execute(
        "SELECT pnl FROM trades WHERE strategy=? AND status='closed' ORDER BY exit_time DESC LIMIT ?",
        (strategy, lookback),
    ).fetchall()
    conn.close()
    if not rows:
        return 0
    wins = sum(1 for r in rows if r["pnl"] and r["pnl"] > 0)
    return wins / len(rows)
