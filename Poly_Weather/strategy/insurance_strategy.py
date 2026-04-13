"""
Insurance Premium Strategy (The Lloyd's Model).
Buy near-certainties at 93-99c, collecting 1-7c premiums at high volume.
"""
import logging
from config import settings
from data.trade_log import get_today_stats, get_open_trades, get_strategy_win_rate

logger = logging.getLogger(__name__)


class InsuranceStrategy:
    def evaluate(
        self,
        market: dict,
        probability: float,
        forecast_confidence: float,
        resolution_confidence: float,
        details: dict,
    ) -> dict | None:
        """Evaluate a market for insurance-grade trading.

        Only trades when:
        - Model probability > 97% (near-certainty)
        - Both forecast and resolution confidence high
        - Edge > 1c (model_prob - market_price)
        """
        yes_price = market.get("yes_price")
        if yes_price is None:
            return None

        no_price = market.get("no_price") or (1.0 - yes_price)
        candidates = market.get("strategy_candidates", [])

        signal = None

        # Check YES side insurance
        if "insurance_yes" in candidates:
            signal = self._evaluate_side(
                market, "YES", yes_price, probability,
                forecast_confidence, resolution_confidence, details,
            )

        # Check NO side insurance (if YES side didn't fire)
        if signal is None and "insurance_no" in candidates:
            signal = self._evaluate_side(
                market, "NO", no_price, 1.0 - probability,
                forecast_confidence, resolution_confidence, details,
            )

        return signal

    def _evaluate_side(
        self,
        market: dict,
        direction: str,
        buy_price: float,
        side_probability: float,
        forecast_confidence: float,
        resolution_confidence: float,
        details: dict,
    ) -> dict | None:
        # Model must say near-certainty
        if side_probability < settings.INSURANCE_MIN_MODEL_PROB:
            return None

        # Confidence gates
        if forecast_confidence < settings.INSURANCE_CONFIDENCE_THRESHOLD:
            return None
        if resolution_confidence < 0.50:
            return None

        # Edge calculation
        edge = side_probability - buy_price
        if edge < settings.INSURANCE_MIN_EDGE:
            return None

        # Daily limits check
        today = get_today_stats("insurance")
        if today["total_bets"] >= settings.INSURANCE_DAILY_BET_LIMIT:
            logger.info("Insurance daily bet limit reached")
            return None
        if today["total_spend"] >= settings.INSURANCE_MAX_DAILY_SPEND:
            logger.info("Insurance daily spend limit reached")
            return None

        # Position count check
        open_positions = get_open_trades("insurance")
        if len(open_positions) >= settings.INSURANCE_MAX_POSITIONS:
            logger.info("Insurance max positions reached")
            return None

        # Win rate check (pause if dropping)
        win_rate = get_strategy_win_rate("insurance", lookback=20)
        if win_rate > 0 and win_rate < 0.90 and today["total_bets"] > 10:
            logger.warning(f"Insurance win rate dropping: {win_rate:.1%} — pausing")
            return None

        token_id = market["yes_token_id"] if direction == "YES" else market["no_token_id"]

        signal = {
            "strategy": "insurance",
            "condition_id": market["condition_id"],
            "question": market["question"],
            "weather_type": market.get("weather_type", ""),
            "location": market.get("location", ""),
            "direction": direction,
            "token_id": token_id,
            "buy_price": buy_price,
            "model_probability": side_probability,
            "forecast_confidence": forecast_confidence,
            "resolution_confidence": resolution_confidence,
            "edge": edge,
            "expected_premium": edge,
            "details": details,
        }

        logger.info(
            f"Insurance signal: {direction} '{market['question'][:50]}' "
            f"@ {buy_price:.3f} edge={edge:.3f} prob={side_probability:.3f}"
        )
        return signal

    def get_position_size(self, signal: dict, budget: float) -> float:
        """Fixed sizing for insurance — volume strategy, not Kelly."""
        return min(settings.INSURANCE_POSITION_SIZE_USDC, budget * 0.10)

    def should_exit(
        self,
        trade: dict,
        new_probability: float,
        new_confidence: float,
    ) -> dict | None:
        """Check if an insurance position should exit early."""
        is_yes = trade["direction"] == "YES"
        side_prob = new_probability if is_yes else (1.0 - new_probability)

        # Forecast flipped — emergency exit
        if side_prob < 0.90:
            return {
                "action": "close",
                "reason": f"Forecast flip: prob dropped to {side_prob:.2f}",
                "urgency": "high",
            }

        # Forecast weakened — flag for monitoring
        if side_prob < 0.95:
            return {
                "action": "monitor",
                "reason": f"Forecast weakened: prob={side_prob:.2f}",
                "urgency": "low",
            }

        return None
