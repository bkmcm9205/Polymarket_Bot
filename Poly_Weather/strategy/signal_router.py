"""
Routes scanned markets to the value strategy.
Groups markets by location to minimize API calls (one forecast per city).
"""
import logging
from collections import defaultdict
from config import settings
from weather.probability_engine import ProbabilityEngine
from strategy.value_strategy import ValueStrategy
from data.trade_log import get_trades_by_condition

logger = logging.getLogger(__name__)


class SignalRouter:
    def __init__(self):
        self.prob_engine = ProbabilityEngine()
        self.value = ValueStrategy()

    def route_markets(self, markets: list[dict]) -> list[dict]:
        """Evaluate markets grouped by location to minimize forecast API calls."""
        signals = []
        seen_conditions = set()

        # Filter to candidates only, skip already-open positions
        candidates = []
        for market in markets:
            cid = market["condition_id"]
            if not market.get("strategy_candidates"):
                continue
            existing = get_trades_by_condition(cid)
            if any(t["status"] == "open" for t in existing):
                continue
            candidates.append(market)

        # Group by location so we fetch forecast once per city
        by_location = defaultdict(list)
        for m in candidates:
            loc = (m.get("location") or "unknown").lower()
            by_location[loc].append(m)

        logger.info(
            f"Signal router: {len(candidates)} candidates across "
            f"{len(by_location)} locations"
        )

        for loc, loc_markets in by_location.items():
            for market in loc_markets:
                condition_id = market["condition_id"]
                if condition_id in seen_conditions:
                    continue

                yes_price = market.get("yes_price", 0.5)
                prob, forecast_conf, res_conf, details = \
                    self.prob_engine.estimate_market_probability(
                        market, market_price=yes_price
                    )

                signal = None
                if settings.VALUE_ENABLED and "value" in market.get("strategy_candidates", []):
                    signal = self.value.evaluate(
                        market, prob, forecast_conf, res_conf, details,
                    )

                if signal:
                    signals.append(signal)
                    seen_conditions.add(condition_id)

        ins_count = sum(1 for s in signals if s["strategy"] == "insurance")
        val_count = sum(1 for s in signals if s["strategy"] == "value")
        logger.info(
            f"Signal router: {len(signals)} signals from {len(candidates)} candidates "
            f"({ins_count} insurance, {val_count} value)"
        )
        return signals
