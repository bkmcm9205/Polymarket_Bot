"""
Weather Market Scanner — Raw scan only (ladder logic moved to executor)
"""
import re
import logging
import requests
from core.gamma_client import GammaClient
from weather.resolution_matcher import parse_resolution_source
from weather.location_db import lookup_location
from config import settings

logger = logging.getLogger(__name__)

WEATHER_TAG_ID = "84"


def classify_weather_market(question: str, description: str = "") -> str | None:
    text = (question + " " + description).lower()
    if "temperature" in text or "°" in text or "highest temp" in text:
        return "temperature"
    return None


def extract_location(question: str) -> str | None:
    match = re.search(r'temperature in (.+?) (?:be|on)', question, re.IGNORECASE)
    if match:
        return match.group(1).strip()
    match2 = re.search(r'in\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)\s+(?:on|in)', question)
    if match2:
        return match2.group(1).strip()
    return None


def extract_threshold(question: str) -> dict | None:
    # "between 52-53°F" or "between 52 and 53°F"
    between_match = re.search(r'between\s+(\d+)[-–]\s*(\d+)\s*°?\s*([fFcC°])', question)
    if between_match:
        low = float(between_match.group(1))
        high = float(between_match.group(2))
        unit = between_match.group(3).upper().replace("°", "")
        return {"type": "temperature_range", "low": low, "high": high, "value": (low + high) / 2, "unit": unit or "F"}

    # "58°F or higher" / "23°C or higher"
    or_higher = re.search(r'(\d+)\s*°?\s*([fFcC])\s*or\s*higher', question, re.IGNORECASE)
    if or_higher:
        return {"type": "temperature", "value": float(or_higher.group(1)), "unit": or_higher.group(2).upper(), "direction": "above"}

    # "be 27°C on" (exact temperature)
    exact_temp = re.search(r'be\s+(\d+)\s*°?\s*([fFcC])\s+on', question, re.IGNORECASE)
    if exact_temp:
        return {"type": "temperature_exact", "value": float(exact_temp.group(1)), "unit": exact_temp.group(2).upper()}

    # Generic temperature
    temp_match = re.search(r'(\d+)\s*°?\s*([fFcC°])', question)
    if temp_match:
        return {"type": "temperature", "value": float(temp_match.group(1)), "unit": temp_match.group(2).upper().replace("°", "") or "F"}

    # Precipitation thresholds
    precip_match = re.search(r'(\d+(?:\.\d+)?)\s*(?:inches?|in\.?|mm|cm)', question, re.IGNORECASE)
    if precip_match:
        return {"type": "measurement", "value": float(precip_match.group(1))}

    cat_match = re.search(r'category\s*(\d)', question, re.IGNORECASE)
    if cat_match:
        return {"type": "category", "value": float(cat_match.group(1))}
    return None


def extract_target_date(question: str) -> str | None:
    """Extract target date from question like 'on April 12' or 'on April 13'."""
    import calendar
    months = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
    months.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})

    match = re.search(r'on\s+(\w+)\s+(\d{1,2})', question, re.IGNORECASE)
    if match:
        month_str = match.group(1).lower()
        day = int(match.group(2))
        month_num = months.get(month_str)
        if month_num:
            from datetime import datetime
            year = datetime.utcnow().year
            return f"{year}-{month_num:02d}-{day:02d}"

    match2 = re.search(r'in\s+(\w+)\s+(\d{4})', question, re.IGNORECASE)
    if match2:
        month_str = match2.group(1).lower()
        month_num = months.get(month_str)
        if month_num:
            return f"{match2.group(2)}-{month_num:02d}-15"

    return None


def detect_direction(question: str) -> str:
    q = question.lower()
    if any(w in q for w in ["or higher", "above", "over", "exceed", "more than", "at least", "higher than", "warmer"]):
        return "above"
    if any(w in q for w in ["or lower", "below", "under", "less than", "at most", "lower than", "cooler", "colder"]):
        return "below"
    if "between" in q:
        return "between"
    if re.search(r'be\s+\d+\s*°', q):
        return "exact"
    return "above"


class WeatherMarketScanner:
    def __init__(self):
        self.gamma = GammaClient()
        self._seen: set[str] = set()

    def scan(self) -> list[dict]:
        raw_markets = self._fetch_all_weather_markets()
        logger.info(f"Raw weather markets discovered: {len(raw_markets)}")

        enriched = []
        for m in raw_markets:
            m = self._enrich_market(m)
            if m.get("location") and m.get("target_date"):
                enriched.append(m)
        logger.info(f"Scanner → {len(enriched)} enriched markets")
        return enriched

    def _fetch_all_weather_markets(self) -> list[dict]:
        all_markets = []
        offset = 0
        while True:
            try:
                resp = requests.get(
                    f"{self.gamma.base_url}/markets",
                    params={
                        "tag_id": WEATHER_TAG_ID,
                        "active": "true",
                        "closed": "false",
                        "limit": 150,
                        "offset": offset,
                        "order": "volume24hr",
                        "ascending": "false",
                    },
                    timeout=20,
                )
                resp.raise_for_status()
                batch = resp.json()
                if not batch:
                    break
                all_markets.extend(batch)
                if len(batch) < 150:
                    break
                offset += 150
            except Exception as e:
                logger.error(f"Fetch error: {e}")
                break
        parsed = []
        for m in all_markets:
            if not m.get("condition_id"):
                continue
            pm = self.gamma.parse_market(m)
            h2r = pm.get("hours_to_resolution")
            if h2r is None or h2r <= 0 or h2r > 72:
                continue
            parsed.append(pm)
        return parsed

    def _enrich_market(self, m: dict) -> dict:
        question = m.get("question", "")
        m["weather_type"] = classify_weather_market(question, m.get("description", ""))
        loc = extract_location(question)
        if loc is None:
            loc_data = lookup_location(question)
            # lookup_location returns a dict with lat/lon/etc but no "name" key
            # Find the canonical city name by reverse-lookup from LOCATIONS
            if isinstance(loc_data, dict):
                from weather.location_db import LOCATIONS
                m["location"] = next((k for k, v in LOCATIONS.items() if v is loc_data), None)
            else:
                m["location"] = loc_data
        else:
            m["location"] = loc
        m["threshold"] = extract_threshold(question)
        m["target_date"] = extract_target_date(question)
        m["resolution_date"] = m["target_date"]
        m["direction_hint"] = detect_direction(question)
        m["resolution"] = parse_resolution_source(m.get("description", ""))
        m["strategy_candidates"] = ["value"] if m.get("weather_type") else []
        return m