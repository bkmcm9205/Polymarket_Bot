"""
Per-strategy P&L tracking and snapshots.
"""
import logging
from datetime import datetime, timezone
from data.database import get_connection
from data.trade_log import get_open_trades, get_today_stats, get_strategy_win_rate

logger = logging.getLogger(__name__)


def snapshot_pnl(total_balance: float):
    """Take a P&L snapshot for both strategies."""
    insurance_open = get_open_trades("insurance")
    value_open = get_open_trades("value")

    insurance_deployed = sum(t["cost_usdc"] for t in insurance_open)
    value_deployed = sum(t["cost_usdc"] for t in value_open)

    insurance_today = get_today_stats("insurance")
    value_today = get_today_stats("value")

    # Total realized P&L
    conn = get_connection()
    ins_total = conn.execute(
        "SELECT COALESCE(SUM(pnl), 0) as total FROM trades WHERE strategy='insurance' AND status='closed'"
    ).fetchone()
    val_total = conn.execute(
        "SELECT COALESCE(SUM(pnl), 0) as total FROM trades WHERE strategy='value' AND status='closed'"
    ).fetchone()

    # Peak balance
    peak_row = conn.execute(
        "SELECT MAX(peak_balance) as peak FROM pnl_snapshots"
    ).fetchone()
    peak = max(total_balance, peak_row["peak"] if peak_row and peak_row["peak"] else total_balance)

    drawdown = (total_balance - peak) / peak if peak > 0 else 0

    conn.execute(
        """INSERT INTO pnl_snapshots
           (timestamp, total_balance, insurance_deployed, value_deployed,
            insurance_pnl_today, value_pnl_today, insurance_pnl_total, value_pnl_total,
            insurance_win_rate, value_win_rate, insurance_bets_today, value_bets_today,
            peak_balance, drawdown)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            datetime.now(timezone.utc).isoformat(),
            total_balance,
            insurance_deployed,
            value_deployed,
            insurance_today["pnl"],
            value_today["pnl"],
            ins_total["total"],
            val_total["total"],
            get_strategy_win_rate("insurance"),
            get_strategy_win_rate("value"),
            insurance_today["total_bets"],
            value_today["total_bets"],
            peak,
            drawdown,
        ),
    )
    conn.commit()
    conn.close()

    logger.info(
        f"PnL snapshot: bal=${total_balance:.2f} ins_dep=${insurance_deployed:.2f} "
        f"val_dep=${value_deployed:.2f} dd={drawdown:.1%}"
    )


def get_daily_report() -> str:
    """Generate a daily report string."""
    ins_today = get_today_stats("insurance")
    val_today = get_today_stats("value")
    ins_wr = get_strategy_win_rate("insurance")
    val_wr = get_strategy_win_rate("value")

    conn = get_connection()
    ins_total_pnl = conn.execute(
        "SELECT COALESCE(SUM(pnl), 0) as total FROM trades WHERE strategy='insurance' AND status='closed'"
    ).fetchone()["total"]
    val_total_pnl = conn.execute(
        "SELECT COALESCE(SUM(pnl), 0) as total FROM trades WHERE strategy='value' AND status='closed'"
    ).fetchone()["total"]
    total_trades = conn.execute(
        "SELECT COUNT(*) as cnt FROM trades WHERE status='closed'"
    ).fetchone()["cnt"]
    conn.close()

    insurance_open = get_open_trades("insurance")
    value_open = get_open_trades("value")

    lines = [
        "=== Poly_Weather Daily Report ===",
        "",
        "-- Insurance (Lloyd's) --",
        f"  Today: {ins_today['total_bets']} bets, ${ins_today['pnl']:+.2f}",
        f"  Win Rate: {ins_wr:.1%} (trailing 100)",
        f"  Open: {len(insurance_open)} positions, ${sum(t['cost_usdc'] for t in insurance_open):.2f} deployed",
        f"  Total P&L: ${ins_total_pnl:+.2f}",
        "",
        "-- Value (Contrarian) --",
        f"  Today: {val_today['total_bets']} bets, ${val_today['pnl']:+.2f}",
        f"  Win Rate: {val_wr:.1%} (trailing 100)",
        f"  Open: {len(value_open)} positions, ${sum(t['cost_usdc'] for t in value_open):.2f} deployed",
        f"  Total P&L: ${val_total_pnl:+.2f}",
        "",
        f"Combined: {total_trades} trades, ${ins_total_pnl + val_total_pnl:+.2f} total P&L",
    ]
    return "\n".join(lines)
