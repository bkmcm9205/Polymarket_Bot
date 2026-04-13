"""
Market discovery and metadata via Gamma API.
Discovers markets by category, filters by volume/resolution, extracts token IDs.
"""
import json
import logging
from datetime import datetime, timezone
import requests
from config import settings

logger = logging.getLogger(__name__)


class GammaClient:
    def __init__(self):
        self.base_url = settings.GAMMA_API_URL
        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/json"})

    def get_active_markets(
        self,
        limit: int = 100,
        offset: int = 0,
        tag: str | None = None,
        order: str = "volume24hr",
    ) -> list[dict]:
        params = {
            "closed": "false",
            "active": "true",
            "limit": limit,
            "offset": offset,
            "order": order,
            "ascending": "false",
        }
        if tag:
            params["tag"] = tag
        try:
            resp = self.session.get(f"{self.base_url}/markets", params=params, timeout=15)
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as e:
            logger.error(f"Gamma API error: {e}")
            return []

    def get_events(
        self,
        active: bool = True,
        limit: int = 50,
        tag: str | None = None,
    ) -> list[dict]:
        params = {
            "active": str(active).lower(),
            "closed": "false",
            "limit": limit,
        }
        if tag:
            params["tag"] = tag
        try:
            resp = self.session.get(f"{self.base_url}/events", params=params, timeout=15)
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as e:
            logger.error(f"Gamma events API error: {e}")
            return []

    def get_market_by_condition_id(self, condition_id: str) -> dict | None:
        try:
            resp = self.session.get(
                f"{self.base_url}/markets",
                params={"conditionId": condition_id},
                timeout=15,
            )
            resp.raise_for_status()
            markets = resp.json()
            return markets[0] if markets else None
        except requests.RequestException as e:
            logger.error(f"Gamma market lookup error: {e}")
            return None

    @staticmethod
    def parse_market(market: dict) -> dict:
        clob_token_ids = market.get("clobTokenIds", [])
        outcome_prices = market.get("outcomePrices", [])

        if isinstance(clob_token_ids, str):
            try:
                clob_token_ids = json.loads(clob_token_ids)
            except (json.JSONDecodeError, TypeError):
                clob_token_ids = []
        if isinstance(outcome_prices, str):
            try:
                outcome_prices = json.loads(outcome_prices)
            except (json.JSONDecodeError, TypeError):
                outcome_prices = []

        yes_token = clob_token_ids[0] if len(clob_token_ids) > 0 else None
        no_token = clob_token_ids[1] if len(clob_token_ids) > 1 else None
        yes_price = float(outcome_prices[0]) if len(outcome_prices) > 0 else None
        no_price = float(outcome_prices[1]) if len(outcome_prices) > 1 else None

        end_date_str = market.get("endDate") or market.get("end_date_iso")
        end_date = None
        days_to_resolution = None
        hours_to_resolution = None
        if end_date_str:
            try:
                end_date = datetime.fromisoformat(end_date_str.replace("Z", "+00:00"))
                delta = end_date - datetime.now(timezone.utc)
                days_to_resolution = delta.days
                hours_to_resolution = delta.total_seconds() / 3600
            except (ValueError, TypeError):
                pass

        return {
            "condition_id": market.get("conditionId"),
            "question": market.get("question", ""),
            "description": market.get("description", ""),
            "yes_token_id": yes_token,
            "no_token_id": no_token,
            "yes_price": yes_price,
            "no_price": no_price,
            "volume_24h": float(market.get("volume24hr", 0) or 0),
            "volume_total": float(market.get("volume", 0) or 0),
            "liquidity": float(market.get("liquidity", 0) or 0),
            "end_date": end_date,
            "days_to_resolution": days_to_resolution,
            "hours_to_resolution": hours_to_resolution,
            "tags": market.get("tags", []),
            "slug": market.get("slug", ""),
            "resolution_source": market.get("resolutionSource", ""),
            "raw": market,
        }

    def discover_markets_by_tag(
        self,
        tag: str,
        min_volume: float = 0,
        min_days: int = 0,
        max_days: int = 60,
    ) -> list[dict]:
        all_markets = []
        offset = 0
        while True:
            batch = self.get_active_markets(limit=100, offset=offset, tag=tag)
            if not batch:
                break
            all_markets.extend(batch)
            if len(batch) < 100:
                break
            offset += 100

        parsed = []
        for m in all_markets:
            pm = self.parse_market(m)
            if pm["yes_token_id"] is None:
                continue
            if pm["volume_total"] < min_volume:
                continue
            if pm["days_to_resolution"] is None:
                continue
            if pm["days_to_resolution"] < min_days or pm["days_to_resolution"] > max_days:
                continue
            parsed.append(pm)

        logger.info(f"Discovered {len(parsed)} {tag} markets (from {len(all_markets)} total)")
        return parsed
