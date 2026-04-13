"""
Unified Trade Executor — FULLY RESTORED + Ladder Support (indentation fixed)
"""
import json
import logging
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor

from config import settings
from core.clob_client import TradingClient
from strategy.market_scanner import WeatherMarketScanner
from strategy.signal_router import SignalRouter
from strategy.insurance_strategy import InsuranceStrategy
from strategy.value_strategy import ValueStrategy

from risk.position_sizer import check_strategy_limits, get_strategy_budget
from risk.exposure_tracker import check_exposure_limits
from risk.drawdown_guard import can_trade

from data.trade_log import log_trade, get_open_trades, close_trade
from data.database import get_connection

from weather.ladder_engine import group_markets_into_ladders, compute_ladder_probabilities, select_best_buckets
from weather.forecast_ensemble import ForecastEnsemble
from weather.location_db import geocode_location

logger = logging.getLogger(__name__)


class TradeExecutor:
    def __init__(self, trading_client: TradingClient | None, bankroll: float):
        self.trading_client = trading_client
        self.bankroll = bankroll
        self.scanner = WeatherMarketScanner()
        self.router = SignalRouter()
        self.insurance = InsuranceStrategy()
        self.value = ValueStrategy()
        self.forecast_ensemble = ForecastEnsemble()
        self._sim_order_counter = 0

    def scan_and_trade(self):
        markets = self.scanner.scan()
        if not markets:
            return

        self._prewarm_forecasts(markets)

        ladders = group_markets_into_ladders(markets)
        ladder_signals = self._process_ladders(ladders)

        handled = {m["condition_id"] for ladder in ladders.values() for m in ladder}
        remaining = [m for m in markets if m["condition_id"] not in handled]
        regular_signals = self.router.route_markets(remaining)

        all_signals = ladder_signals + regular_signals

        executed = 0
        for signal in all_signals:
            if not can_trade(signal.get("strategy", "value"))[0]:
                continue
            if self._execute_signal(signal):
                executed += 1

        if executed:
            logger.info(f"Executed {executed} signals")

    def _prewarm_forecasts(self, markets):
        locations = set()
        for m in markets:
            loc = m.get("location")
            if loc:
                coords = geocode_location(loc)
                if coords:
                    locations.add((loc, *coords))
        if not locations:
            return

        def prefetch(item):
            name, lat, lon = item
            try:
                self.forecast_ensemble.get_temperature_forecast(lat, lon, datetime.now(timezone.utc).strftime("%Y-%m-%d"), name)
            except Exception:
                pass

        with ThreadPoolExecutor(max_workers=5) as pool:
            list(pool.map(prefetch, locations))
        logger.info(f"Pre-warmed {len(locations)} locations")

    def _process_ladders(self, ladders: dict) -> list[dict]:
        signals = []
        for key, ladder_markets in ladders.items():
            if len(ladder_markets) < 3:
                continue
            try:
                sample = ladder_markets[0]
                location = sample.get("location")
                coords = geocode_location(location)
                if not coords:
                    continue
                forecast = self.forecast_ensemble.get_temperature_forecast(coords[0], coords[1], sample.get("target_date"))
                members = forecast.get("all_members", [])
                if len(members) < 8:
                    continue
                mean = sum(members) / len(members)
                std = (sum((x - mean)**2 for x in members) / len(members))**0.5

                probs = compute_ladder_probabilities(ladder_markets, mean, std)
                best = select_best_buckets(ladder_markets, probs, max_bets_per_ladder=settings.LADDER_MAX_LEGS, min_edge=settings.LADDER_MIN_EDGE)

                for b in best:
                    signals.append({
                        "strategy": "value",
                        "condition_id": b["market"]["condition_id"],
                        "question": b["market"]["question"],
                        "weather_type": "temperature",
                        "location": location,
                        "direction": "YES",
                        "token_id": b["market"].get("yes_token_id"),
                        "buy_price": b["market"]["yes_price"],
                        "model_probability": b.get("ladder_prob") or b.get("model_prob"),
                        "edge": b["edge"],
                        "expected_value": b.get("ev", 0),
                        "details": {"source": "ladder", "ladder_key": key}
                    })
            except Exception as e:
                logger.debug(f"Ladder {key} failed: {e}")
        return signals

    def _execute_signal(self, signal: dict) -> bool:
        strategy = signal["strategy"]
        budget = get_strategy_budget(strategy, self.bankroll)
        if strategy == "insurance":
            size_usdc = self.insurance.get_position_size(signal, budget)
        else:
            size_usdc = self.value.get_position_size(signal, budget)

        if size_usdc < settings.MIN_ORDER_SIZE_USDC:
            return False

        ok, size_usdc, _ = check_strategy_limits(strategy, signal["condition_id"], size_usdc, self.bankroll)
        if not ok:
            return False
        ok, size_usdc, _ = check_exposure_limits(signal, size_usdc, self.bankroll)
        if not ok:
            return False

        price = signal["buy_price"]
        shares = size_usdc / price

        if settings.SIMULATION_MODE:
            self._sim_execute(signal, price, shares, size_usdc)
        else:
            self._live_execute(signal, price, shares, size_usdc)
        return True

    # === YOUR ORIGINAL METHODS (restored verbatim) ===
    def _live_execute(self, signal, price, shares, size_usdc):
        if not self.trading_client:
            return None
        try:
            resp = self.trading_client.place_limit_order(token_id=signal["token_id"], side="BUY", price=round(price, 2), size=round(shares, 1))
            self._log_signal_and_trade(signal, price, shares, size_usdc, resp.get("orderID", ""))
            logger.info(f"LIVE BUY {shares:.1f} @ {price:.3f} — {signal['question'][:50]}")
            return resp
        except Exception as e:
            logger.error(f"Live execution failed: {e}")
            return None

    def _sim_execute(self, signal, price, shares, size_usdc):
        self._sim_order_counter += 1
        sim_order_id = f"SIM-{self._sim_order_counter:06d}"
        self._log_signal_and_trade(signal, price, shares, size_usdc, sim_order_id)
        logger.info(f"SIM BUY {shares:.1f} @ {price:.3f} — {signal['question'][:50]}")
        return {"orderID": sim_order_id, "simulated": True}

    def _log_signal_and_trade(self, signal, price, shares, size_usdc, order_id):
        """Log both the signal and the trade atomically in one transaction."""
        conn = get_connection()
        try:
            cursor = conn.execute(
                """INSERT INTO trades
                   (strategy, condition_id, token_id, question, side, direction, price, size,
                    cost_usdc, order_id, status, entry_time, weather_type, location,
                    resolution_source, model_probability, forecast_confidence,
                    resolution_confidence, edge, notes)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    signal["strategy"], signal["condition_id"], signal["token_id"],
                    signal["question"], "BUY", signal["direction"], price, shares,
                    size_usdc, order_id, datetime.now(timezone.utc).isoformat(),
                    signal.get("weather_type", ""), signal.get("location", ""),
                    "", signal.get("model_probability", 0),
                    signal.get("forecast_confidence", 0),
                    signal.get("resolution_confidence", 0),
                    signal.get("edge", 0), json.dumps(signal.get("details", {})),
                ),
            )
            trade_id = cursor.lastrowid

            conn.execute(
                """INSERT INTO signals (strategy, condition_id, question, market_price,
                   estimated_probability, edge, confidence, action, timestamp, details)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    signal["strategy"], signal["condition_id"], signal["question"],
                    signal["buy_price"], signal.get("model_probability", 0),
                    signal.get("edge", 0), signal.get("forecast_confidence", 0),
                    f"BUY_{signal['direction']}",
                    datetime.now(timezone.utc).isoformat(),
                    json.dumps(signal.get("details", {})),
                ),
            )
            conn.commit()
        except Exception as e:
            conn.rollback()
            logger.error(f"DB write failed: {e}")
        finally:
            conn.close()

    def check_forecasts(self):
        """Re-check forecasts for open positions and exit if needed."""
        from weather.probability_engine import ProbabilityEngine
        prob_engine = ProbabilityEngine()

        for strategy_name in ["insurance", "value"]:
            positions = get_open_trades(strategy_name)
            if not positions:
                continue

            strategy_obj = self.insurance if strategy_name == "insurance" else self.value
            logger.info(f"Forecast recheck: {len(positions)} {strategy_name} positions")

            for trade in positions:
                try:
                    self._recheck_position(trade, strategy_obj, prob_engine)
                except Exception as e:
                    logger.error(f"Recheck error for trade {trade['id']}: {e}")

    def _recheck_position(self, trade, strategy_obj, prob_engine):
        """Re-check a single position against updated forecasts and current market price."""
        conn = get_connection()
        signal_row = conn.execute(
            "SELECT details FROM signals WHERE condition_id=? ORDER BY timestamp DESC LIMIT 1",
            (trade["condition_id"],),
        ).fetchone()
        conn.close()

        if not signal_row:
            return

        try:
            details = json.loads(signal_row["details"])
        except (json.JSONDecodeError, TypeError):
            return

        from core.gamma_client import GammaClient
        gamma = GammaClient()
        current_market = gamma.get_market_by_condition_id(trade["condition_id"])
        current_yes_price = trade["price"]
        if current_market:
            parsed = gamma.parse_market(current_market)
            if parsed["yes_price"] is not None:
                current_yes_price = parsed["yes_price"]

        market = {
            "condition_id": trade["condition_id"],
            "question": trade["question"],
            "weather_type": details.get("weather_type", "temperature"),
            "location": details.get("location"),
            "threshold": details.get("threshold"),
            "description": "",
            "days_to_resolution": max(0, (details.get("days_to_resolution", 7) - 1)),
        }

        new_prob, new_conf, _, _ = prob_engine.estimate_market_probability(
            market, market_price=current_yes_price
        )

        exit_signal = strategy_obj.should_exit(
            trade, new_prob, new_conf, current_market_price=current_yes_price
        )
        if exit_signal and exit_signal["action"] == "close":
            is_yes = trade["direction"] == "YES"
            if is_yes:
                sell_price = max(0.01, current_yes_price - 0.01)
            else:
                sell_price = max(0.01, (1.0 - current_yes_price) - 0.01)

            pnl = (sell_price - trade["price"]) * trade["size"]

            logger.warning(
                f"Exit {trade['strategy']} trade {trade['id']}: {exit_signal['reason']} "
                f"sell@{sell_price:.3f} pnl=${pnl:.2f}"
            )
            if not settings.SIMULATION_MODE and self.trading_client:
                try:
                    self.trading_client.place_limit_order(
                        token_id=trade["token_id"],
                        side="SELL",
                        price=round(sell_price, 2),
                        size=round(trade["size"], 1),
                    )
                except Exception as e:
                    logger.error(f"Exit order failed: {e}")

            close_trade(trade["id"], sell_price, pnl)

    def check_resolutions(self):
        """Check if any open positions have resolved and calculate P&L."""
        from core.gamma_client import GammaClient
        gamma = GammaClient()
        positions = get_open_trades()
        if not positions:
            return

        resolved_count = 0
        total_pnl = 0

        for trade in positions:
            try:
                market = gamma.get_market_by_condition_id(trade["condition_id"])
                if not market:
                    continue

                is_closed = market.get("closed", False)
                if not is_closed:
                    continue

                outcome_prices = market.get("outcomePrices", "[]")
                if isinstance(outcome_prices, str):
                    outcome_prices = json.loads(outcome_prices)

                yes_final = float(outcome_prices[0]) if outcome_prices else 0
                no_final = float(outcome_prices[1]) if len(outcome_prices) > 1 else 0

                is_yes = trade["direction"] == "YES"
                exit_price = yes_final if is_yes else no_final

                pnl = (exit_price - trade["price"]) * trade["size"]

                close_trade(trade["id"], exit_price, pnl)
                resolved_count += 1
                total_pnl += pnl

                won = "WIN" if pnl > 0 else "LOSS"
                logger.info(
                    f"RESOLVED [{won}] {trade['direction']} @{trade['price']:.3f} -> "
                    f"{exit_price:.3f} pnl=${pnl:+.2f} | {trade['question'][:50]}"
                )

                from alerts.telegram_bot import send_alert_sync
                emoji = "✅" if pnl > 0 else "❌"
                send_alert_sync(
                    f"{emoji} *{won}* ${pnl:+.2f}\n"
                    f"{trade['direction']} @{trade['price']:.3f} -> {exit_price:.3f}\n"
                    f"`{trade['question'][:55]}`"
                )

            except Exception as e:
                logger.error(f"Resolution check error for trade {trade['id']}: {e}")

        if resolved_count:
            logger.info(f"Resolved {resolved_count} positions, total P&L: ${total_pnl:+.2f}")

    def update_bankroll(self, new_bankroll: float):
        self.bankroll = new_bankroll

    def get_status(self) -> dict:
        value_pos = get_open_trades("value")
        return {
            "mode": "SIMULATION" if settings.SIMULATION_MODE else "LIVE",
            "bankroll": self.bankroll,
            "value_positions": len(value_pos),
            "value_deployed": sum(t["cost_usdc"] for t in value_pos),
        }