"""
Dual-mode position sizing: fixed (insurance) + Kelly (value).
Enforces per-strategy budgets and global limits.
"""
import logging
from config import settings
from data.trade_log import get_open_trades

logger = logging.getLogger(__name__)


def get_strategy_budget(strategy: str, total_bankroll: float) -> float:
    """Available budget for a strategy."""
    if strategy == "insurance":
        fraction = settings.INSURANCE_BUDGET_FRACTION
    else:
        fraction = settings.VALUE_BUDGET_FRACTION
    return total_bankroll * settings.MAX_TOTAL_DEPLOYMENT * fraction


def check_strategy_limits(
    strategy: str,
    condition_id: str,
    proposed_size: float,
    total_bankroll: float,
) -> tuple[bool, float, str]:
    """Check if a proposed position respects all risk limits.

    Returns: (allowed, adjusted_size, reason)
    """
    all_open = get_open_trades()
    strategy_open = [t for t in all_open if t["strategy"] == strategy]

    # 1. Total deployment cap
    total_deployed = sum(t["cost_usdc"] for t in all_open)
    max_deploy = total_bankroll * settings.MAX_TOTAL_DEPLOYMENT
    if total_deployed >= max_deploy:
        return False, 0, f"Max total deployment: ${total_deployed:.0f}/${max_deploy:.0f}"

    # 2. Strategy budget
    budget = get_strategy_budget(strategy, total_bankroll)
    strategy_deployed = sum(t["cost_usdc"] for t in strategy_open)
    if strategy_deployed >= budget:
        return False, 0, f"{strategy} budget exhausted: ${strategy_deployed:.0f}/${budget:.0f}"

    # 3. Per-market exposure
    market_deployed = sum(t["cost_usdc"] for t in all_open if t["condition_id"] == condition_id)
    max_market = total_bankroll * settings.MAX_SINGLE_MARKET_EXPOSURE
    if market_deployed >= max_market:
        return False, 0, f"Max market exposure for {condition_id[:10]}"

    # 4. Adjust to fit
    remaining_total = max_deploy - total_deployed
    remaining_strategy = budget - strategy_deployed
    remaining_market = max_market - market_deployed
    adjusted = min(proposed_size, remaining_total, remaining_strategy, remaining_market)

    # 5. Minimum
    if adjusted < settings.MIN_ORDER_SIZE_USDC:
        return False, 0, f"Below minimum: ${adjusted:.2f}"

    if adjusted < proposed_size:
        logger.info(f"Position sized down: ${proposed_size:.2f} -> ${adjusted:.2f}")

    return True, adjusted, "ok"
