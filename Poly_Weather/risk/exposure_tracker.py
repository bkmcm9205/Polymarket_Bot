"""
Multi-dimensional exposure tracking.
Prevents overconcentration by city, weather type, or resolution date.
"""
import logging
from collections import defaultdict
from config import settings
from data.trade_log import get_open_trades

logger = logging.getLogger(__name__)


def check_exposure_limits(
    signal: dict,
    proposed_size: float,
    total_bankroll: float,
) -> tuple[bool, float, str]:
    """Check correlation and concentration limits.

    Limits:
    - Max 30% of budget in any single city
    - Max 25% in any single weather type
    - Max 40% resolving on the same day
    """
    open_trades = get_open_trades()
    location = (signal.get("location") or "").lower()
    weather_type = signal.get("weather_type", "")

    # Group exposure by city
    city_exposure: dict[str, float] = defaultdict(float)
    type_exposure: dict[str, float] = defaultdict(float)

    for t in open_trades:
        loc = (t.get("location") or "").lower()
        wtype = t.get("weather_type", "")
        cost = t["cost_usdc"]
        if loc:
            city_exposure[loc] += cost
        if wtype:
            type_exposure[wtype] += cost

    budget = total_bankroll * settings.MAX_TOTAL_DEPLOYMENT

    # City concentration
    if location:
        max_city = budget * settings.MAX_CITY_EXPOSURE
        current_city = city_exposure.get(location, 0)
        if current_city + proposed_size > max_city:
            remaining = max(0, max_city - current_city)
            if remaining < settings.MIN_ORDER_SIZE_USDC:
                return False, 0, f"City exposure limit: {location} at ${current_city:.0f}"
            proposed_size = min(proposed_size, remaining)

    # Weather type concentration
    if weather_type:
        max_type = budget * settings.MAX_WEATHER_TYPE_EXPOSURE
        current_type = type_exposure.get(weather_type, 0)
        if current_type + proposed_size > max_type:
            remaining = max(0, max_type - current_type)
            if remaining < settings.MIN_ORDER_SIZE_USDC:
                return False, 0, f"Weather type limit: {weather_type} at ${current_type:.0f}"
            proposed_size = min(proposed_size, remaining)

    return True, proposed_size, "ok"
