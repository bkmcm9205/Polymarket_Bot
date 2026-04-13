"""
Order placement, cancellation, position queries via CLOB API.
Wraps py-clob-client with error handling and logging.
"""
import logging
import time
from py_clob_client.clob_types import (
    OrderArgs,
    MarketOrderArgs,
    OrderType,
    BalanceAllowanceParams,
    AssetType,
    OpenOrderParams,
    TradeParams,
)
from py_clob_client.order_builder.constants import BUY, SELL
from core.auth import create_client

logger = logging.getLogger(__name__)


class TradingClient:
    def __init__(self):
        self.client = create_client(with_creds=True)

    def get_usdc_balance(self) -> float:
        result = self.client.get_balance_allowance(
            params=BalanceAllowanceParams(asset_type=AssetType.COLLATERAL)
        )
        return float(result.get("balance", 0)) / 1e6

    def get_share_balance(self, token_id: str) -> float:
        result = self.client.get_balance_allowance(
            params=BalanceAllowanceParams(
                asset_type=AssetType.CONDITIONAL,
                token_id=token_id,
            )
        )
        return float(result.get("balance", 0)) / 1e6

    def place_limit_order(
        self,
        token_id: str,
        side: str,
        price: float,
        size: float,
        expiration_seconds: int | None = None,
    ) -> dict:
        order_side = BUY if side.upper() == "BUY" else SELL
        kwargs = {
            "token_id": token_id,
            "price": price,
            "size": size,
            "side": order_side,
        }
        if expiration_seconds:
            kwargs["expiration"] = str(int(time.time()) + expiration_seconds)
            order_type = OrderType.GTD
        else:
            order_type = OrderType.GTC

        order_args = OrderArgs(**kwargs)
        signed_order = self.client.create_order(order_args)
        resp = self.client.post_order(signed_order, order_type)
        logger.info(
            f"Limit order: {side} {size:.1f}@{price:.3f} "
            f"(token={token_id[:20]}...) -> {resp}"
        )
        return resp

    def place_market_order(self, token_id: str, side: str, amount_usdc: float) -> dict:
        order_side = BUY if side.upper() == "BUY" else SELL
        order_args = MarketOrderArgs(
            token_id=token_id,
            amount=amount_usdc,
            side=order_side,
        )
        signed_order = self.client.create_market_order(order_args)
        resp = self.client.post_order(signed_order, orderType=OrderType.FOK)
        logger.info(
            f"Market order: {side} ${amount_usdc:.2f} "
            f"(token={token_id[:20]}...) -> {resp}"
        )
        return resp

    def cancel_order(self, order_id: str) -> dict:
        resp = self.client.cancel(order_id=order_id)
        logger.info(f"Order cancelled: {order_id} -> {resp}")
        return resp

    def cancel_all_orders(self) -> dict:
        resp = self.client.cancel_all()
        logger.info(f"All orders cancelled -> {resp}")
        return resp

    def get_open_orders(self, market_condition_id: str | None = None) -> list:
        params = OpenOrderParams()
        if market_condition_id:
            params = OpenOrderParams(market=market_condition_id)
        return self.client.get_orders(params)

    def get_trades(self, market_condition_id: str | None = None) -> list:
        params = TradeParams()
        if market_condition_id:
            params = TradeParams(market=market_condition_id)
        return self.client.get_trades(params)
