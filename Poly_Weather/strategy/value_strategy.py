"""
Value Betting Strategy — mirrors the $25k weather trader.

The trader bets on DAILY resolution weather markets (1-3 days out):
- Buys YES below 10-15c when model says higher probability
- Buys NO above 40-50c (NO below 60c) when model says lower probability
- Also collects premiums: buy YES at 90-99c on near-certainties
- Risks <$1 per position on value, $1-2 on premiums
- Bets on ALL market types: exact temp, between ranges, directional thresholds

CRITICAL: Only trades markets that RESOLVE WITHIN 3 DAYS (daily markets).
Skips long-dated seasonal markets (July 31, December 31 end dates).
"""
import logging
import math
from config import settings
from data.trade_log import get_open_trades

logger = logging.getLogger(__name__)


def kelly_size(
    edge: float, probability: float, bankroll: float,
    kelly_fraction: float = 0.15, max_position_pct: float = 0.08,
) -> float:
    if edge <= 0 or probability <= 0 or probability >= 1:
        return 0
    market_price = max(0.01, min(0.99, probability - abs(edge)))
    b = (1.0 / market_price) - 1.0
    if b <= 0:
        return 0
    full_kelly = (b * probability - (1.0 - probability)) / b
    if full_kelly <= 0:
        return 0
    fractional = min(full_kelly * kelly_fraction, max_position_pct)
    return max(0, bankroll * fractional)


class ValueStrategy:
    def evaluate(
        self,
        market: dict,
        probability: float,
        forecast_confidence: float,
        resolution_confidence: float,
        details: dict,
    ) -> dict | None:
        """Evaluate a daily weather market for value.

        CRITICAL GATE: only trades markets resolving within 3 days.
        """
        yes_price = market.get("yes_price")
        if yes_price is None:
            return None

        # HARD FILTER: must resolve within 3 days (72 hours)
        hours = market.get("hours_to_resolution")
        if hours is None or hours <= 0 or hours > 72:
            return None

        no_price = market.get("no_price") or (1.0 - yes_price)

        # Position count check
        open_positions = get_open_trades("value")
        if len(open_positions) >= settings.VALUE_MAX_POSITIONS:
            return None

        # Confidence gate
        if forecast_confidence < settings.VALUE_CONFIDENCE_THRESHOLD:
            return None

        # === ONLY PLAY: BUY YES cheap (5-15c) — model says underpriced ===
        if 0.05 <= yes_price <= settings.VALUE_YES_MAX_PRICE:
            edge = probability - yes_price
            min_edge = settings.VALUE_MIN_EDGE
            if edge >= min_edge:
                ev = (probability * (1.0 / yes_price - 1.0)) - (1.0 - probability)
                if ev >= settings.VALUE_MIN_EV:
                    return self._make_signal(
                        market, "YES", market["yes_token_id"], yes_price,
                        probability, forecast_confidence, resolution_confidence,
                        edge, ev, details,
                    )

        return None

    def _make_signal(
        self, market, direction, token_id, buy_price,
        model_prob, forecast_conf, res_conf, edge, ev, details,
    ) -> dict:
        logger.info(
            f"Signal: {direction} '{market['question'][:50]}' "
            f"@{buy_price:.3f} edge={edge:.3f} prob={model_prob:.3f}"
        )
        return {
            "strategy": "value",
            "condition_id": market["condition_id"],
            "question": market["question"],
            "weather_type": market.get("weather_type", ""),
            "location": market.get("location", ""),
            "direction": direction,
            "token_id": token_id,
            "buy_price": buy_price,
            "model_probability": model_prob,
            "forecast_confidence": forecast_conf,
            "resolution_confidence": res_conf,
            "edge": edge,
            "expected_value": ev,
            "details": details,
        }

    def get_position_size(self, signal: dict, budget: float) -> float:
        """Kelly-sized, capped small."""
        buy_price = signal["buy_price"]
        if buy_price >= 0.90:
            return min(settings.VALUE_POSITION_SIZE_MAX, 2.0)
        size = kelly_size(
            edge=signal["edge"],
            probability=signal["model_probability"],
            bankroll=budget,
            kelly_fraction=settings.VALUE_KELLY_FRACTION,
            max_position_pct=settings.VALUE_MAX_POSITION_PCT,
        )
        return max(settings.VALUE_POSITION_SIZE_MIN, min(settings.VALUE_POSITION_SIZE_MAX, size))

    def should_exit(
        self, trade: dict, new_probability: float, new_confidence: float,
        current_market_price: float | None = None,
    ) -> dict | None:
        is_yes = trade["direction"] == "YES"
        entry_price = trade["price"]
        if is_yes:
            new_edge = new_probability - entry_price
        else:
            new_edge = (1.0 - new_probability) - entry_price

        if new_edge < -0.05:
            return {"action": "close", "reason": f"Edge reversed: {new_edge:.2f}", "urgency": "high"}
        if new_edge < 0.02:
            return {"action": "close", "reason": f"Edge gone: {new_edge:.2f}", "urgency": "medium"}
        return None
