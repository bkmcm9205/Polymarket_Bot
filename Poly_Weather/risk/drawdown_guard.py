"""
Per-strategy and global drawdown halts.
"""
import logging
from datetime import datetime, timezone, timedelta
from config import settings
from data.database import get_bot_state, set_bot_state
from data.trade_log import get_consecutive_losses, get_today_stats

logger = logging.getLogger(__name__)


_live_bankroll: float = settings.TOTAL_BUDGET_USDC


def update_bankroll(bankroll: float):
    """Called by main.py to keep the drawdown guard in sync with actual balance."""
    global _live_bankroll
    _live_bankroll = bankroll


def can_trade(strategy: str) -> tuple[bool, str]:
    """Check if trading is allowed for a strategy.

    Checks: manual halt, loss streaks, daily loss, global drawdown.
    """
    halt = get_bot_state(f"{strategy}_halt")
    if halt == "true":
        return False, "Manual halt active"

    global_halt = get_bot_state("global_halt")
    if global_halt == "true":
        return False, "Global halt active"

    cooldown_until = get_bot_state(f"{strategy}_cooldown_until")
    if cooldown_until:
        try:
            until = datetime.fromisoformat(cooldown_until)
            if datetime.now(timezone.utc) < until:
                return False, f"Cooldown until {until.strftime('%H:%M UTC')}"
        except ValueError:
            pass

    streak_threshold = settings.VALUE_LOSS_STREAK_THRESHOLD
    losses = get_consecutive_losses(strategy)
    if losses >= streak_threshold:
        cooldown = datetime.now(timezone.utc) + timedelta(hours=settings.LOSS_STREAK_COOLDOWN_HOURS)
        set_bot_state(f"{strategy}_cooldown_until", cooldown.isoformat())
        logger.warning(f"{strategy} hit {losses} consecutive losses — cooldown until {cooldown}")
        return False, f"{losses} consecutive losses"

    # Daily loss limit — uses LIVE bankroll, not static config
    today = get_today_stats(strategy)
    daily_limit = _live_bankroll * settings.DAILY_LOSS_LIMIT
    if today["pnl"] < daily_limit:
        logger.warning(f"{strategy} daily loss limit: ${today['pnl']:.2f} (limit: ${daily_limit:.2f})")
        return False, f"Daily loss: ${today['pnl']:.2f}"

    return True, "ok"


def halt_strategy(strategy: str):
    set_bot_state(f"{strategy}_halt", "true")
    logger.warning(f"{strategy} manually halted")


def resume_strategy(strategy: str):
    set_bot_state(f"{strategy}_halt", "false")
    set_bot_state(f"{strategy}_cooldown_until", "")
    logger.info(f"{strategy} resumed")


def halt_all():
    set_bot_state("global_halt", "true")
    logger.warning("Global halt activated")


def resume_all():
    set_bot_state("global_halt", "false")
    logger.info("Global halt lifted")
