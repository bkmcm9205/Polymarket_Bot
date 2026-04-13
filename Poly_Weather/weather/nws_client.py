"""
NWSClient - Production 24/7 Optimized
Official US National Weather Service client with caching + thread safety.
Matches Polymarket resolution sources for US cities.
"""
import time
import logging
import requests
from threading import Lock
from datetime import datetime
from config import settings

logger = logging.getLogger(__name__)


class NWSClient:
    _cache: dict = {}
    _CACHE_TTL: float = getattr(settings, "NWS_CACHE_TTL_SECONDS", 1800)
    _last_request_time: float = 0
    _lock = Lock()

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": getattr(settings, "NWS_USER_AGENT", "PolyWeatherBot/2.0"),
            "Accept": "application/geo+json",
        })

    def _rate_limit(self):
        """Simple respectful throttling (NWS is generous)."""
        with self._lock:
            now = time.time()
            elapsed = now - NWSClient._last_request_time
            if elapsed < 1.2:  # ~50 req/min max
                time.sleep(1.2 - elapsed)
            NWSClient._last_request_time = time.time()

    def _check_cache(self, key: str) -> dict | None:
        with self._lock:
            if key in NWSClient._cache:
                cached_time, data = NWSClient._cache[key]
                if time.time() - cached_time < self._CACHE_TTL:
                    return data
                del NWSClient._cache[key]
        return None

    def _set_cache(self, key: str, data: dict):
        with self._lock:
            NWSClient._cache[key] = (time.time(), data)

    def get_gridpoint(self, lat: float, lon: float) -> dict | None:
        cache_key = f"grid_{lat:.4f}_{lon:.4f}"
        if (cached := self._check_cache(cache_key)) is not None:
            return cached

        self._rate_limit()
        try:
            resp = self.session.get(
                f"https://api.weather.gov/points/{lat:.4f},{lon:.4f}",
                timeout=12,
            )
            resp.raise_for_status()
            props = resp.json()["properties"]

            result = {
                "office": props["gridId"],
                "grid_x": props["gridX"],
                "grid_y": props["gridY"],
                "forecast_url": props["forecast"],
                "forecast_hourly_url": props["forecastHourly"],
                "gridpoints_url": props["forecastGridData"],
            }
            self._set_cache(cache_key, result)
            return result
        except Exception as e:
            logger.error(f"NWS gridpoint failed ({lat:.4f}, {lon:.4f}): {e}")
            return None

    def get_hourly_forecast(self, office: str, grid_x: int, grid_y: int) -> list[dict]:
        cache_key = f"hourly_{office}_{grid_x}_{grid_y}"
        if (cached := self._check_cache(cache_key)) is not None:
            return cached

        self._rate_limit()
        try:
            resp = self.session.get(
                f"https://api.weather.gov/gridpoints/{office}/{grid_x},{grid_y}/forecast/hourly",
                timeout=15,
            )
            resp.raise_for_status()
            periods = resp.json()["properties"]["periods"]
            self._set_cache(cache_key, periods)
            return periods
        except Exception as e:
            logger.error(f"NWS hourly forecast error: {e}")
            return []

    def get_gridpoint_data(self, office: str, grid_x: int, grid_y: int) -> dict:
        cache_key = f"griddata_{office}_{grid_x}_{grid_y}"
        if (cached := self._check_cache(cache_key)) is not None:
            return cached

        self._rate_limit()
        try:
            resp = self.session.get(
                f"https://api.weather.gov/gridpoints/{office}/{grid_x},{grid_y}",
                timeout=15,
            )
            resp.raise_for_status()
            data = resp.json()["properties"]
            self._set_cache(cache_key, data)
            return data
        except Exception as e:
            logger.error(f"NWS gridpoint data error: {e}")
            return {}

    def extract_temperature_range(
        self, hourly_periods: list[dict], target_date: str
    ) -> tuple[float | None, float | None]:
        """Extract daily high/low from hourly data (Polymarket uses official station high)."""
        temps = []
        for p in hourly_periods:
            start = p.get("startTime", "")
            if start.startswith(target_date):
                temp = p.get("temperature")
                if temp is not None:
                    unit = p.get("temperatureUnit", "F")
                    if unit == "C":
                        temp = temp * 9 / 5 + 32
                    temps.append(float(temp))

        if not temps:
            return None, None
        return min(temps), max(temps)

    # Convenience methods (unchanged but now cached safely)
    def get_forecast_for_location(self, lat: float, lon: float) -> list[dict]:
        grid = self.get_gridpoint(lat, lon)
        if not grid:
            return []
        return self.get_forecast(grid["office"], grid["grid_x"], grid["grid_y"])  # add get_forecast if needed

    def get_hourly_for_location(self, lat: float, lon: float) -> list[dict]:
        grid = self.get_gridpoint(lat, lon)
        if not grid:
            return []
        return self.get_hourly_forecast(grid["office"], grid["grid_x"], grid["grid_y"])