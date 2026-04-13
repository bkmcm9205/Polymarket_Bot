"""
Paper trading client — simulates fills without real orders.
Used when SIMULATION_MODE = True.
"""
import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


class PaperTradingClient:
    """Drop-in replacement for TradingClient that simulates all operations."""

    def __init__(self, starting_balance: float = 200.0):
        self.balance = starting_balance
        self._positions: dict[str, float] = {}  # token_id -> shares
        self._order_counter = 0

    def get_usdc_balance(self) -> float:
        return self.balance

    def get_share_balance(self, token_id: str) -> float:
        return self._positions.get(token_id, 0)

    def place_limit_order(
        self,
        token_id: str,
        side: str,
        price: float,
        size: float,
        expiration_seconds: int | None = None,
    ) -> dict:
        self._order_counter += 1
        order_id = f"PAPER-{self._order_counter:06d}"
        cost = price * size

        if side.upper() == "BUY":
            if cost > self.balance:
                logger.warning(f"Paper: insufficient balance for ${cost:.2f}")
                return {"orderID": order_id, "status": "rejected", "reason": "insufficient_balance"}
            self.balance -= cost
            self._positions[token_id] = self._positions.get(token_id, 0) + size
        else:
            self.balance += cost
            self._positions[token_id] = self._positions.get(token_id, 0) - size

        logger.info(f"Paper order: {side} {size:.1f}@{price:.3f} = ${cost:.2f} (bal=${self.balance:.2f})")
        return {"orderID": order_id, "status": "filled", "simulated": True}

    def place_market_order(self, token_id: str, side: str, amount_usdc: float) -> dict:
        return self.place_limit_order(token_id, side, 0.50, amount_usdc / 0.50)

    def cancel_order(self, order_id: str) -> dict:
        return {"status": "cancelled", "orderID": order_id}

    def cancel_all_orders(self) -> dict:
        return {"status": "all_cancelled"}

    def get_open_orders(self, market_condition_id: str | None = None) -> list:
        return []

    def get_trades(self, market_condition_id: str | None = None) -> list:
        return []
