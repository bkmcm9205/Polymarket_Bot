"""
OpenMeteoClient - Production 24/7 Optimized
Rate-limited, cached, thread-safe ensemble client.
"""
import time
import logging
import requests
from datetime import date
from threading import Lock
from config import settings

logger = logging.getLogger(__name__)


class OpenMeteoClient:
    _cache: dict = {}
    _CACHE_TTL: float = settings.OPEN_METEO_CACHE_TTL_SECONDS
    _last_request_time: float = 0
    _daily_request_count: int = 0
    _counter_date: str = ""
    _rate_limited_until: float = 0
    _lock = Lock()  # Thread safety for shared counters/cache

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "PolyWeatherBot/2.0 (+https://github.com/bkmcm9205)",
            "Accept": "application/json",
        })

    def _rate_limit(self) -> bool:
        """Thread-safe rate limiting. Sleep is outside the lock so other threads aren't blocked."""
        sleep_time = 0.0
        with self._lock:
            now = time.time()

            if now < OpenMeteoClient._rate_limited_until:
                return False

            # Daily reset
            today = date.today().isoformat()
            if today != OpenMeteoClient._counter_date:
                OpenMeteoClient._daily_request_count = 0
                OpenMeteoClient._counter_date = today

            if OpenMeteoClient._daily_request_count >= settings.OPEN_METEO_DAILY_LIMIT:
                logger.warning("Open-Meteo daily limit reached — skipping")
                return False

            # Calculate sleep needed but don't sleep while holding the lock
            elapsed = now - OpenMeteoClient._last_request_time
            if elapsed < settings.OPEN_METEO_RATE_LIMIT_SECONDS:
                sleep_time = settings.OPEN_METEO_RATE_LIMIT_SECONDS - elapsed

            # Reserve our slot before releasing the lock
            OpenMeteoClient._last_request_time = now + sleep_time
            OpenMeteoClient._daily_request_count += 1

        # Sleep outside the lock — other threads can proceed with their own slots
        if sleep_time > 0:
            time.sleep(sleep_time)

        return True

    def _handle_429(self):
        """Exponential backoff on rate limit."""
        with self._lock:
            OpenMeteoClient._rate_limited_until = time.time() + 600
            logger.warning("Open-Meteo 429 — backing off 10 minutes")

    def _check_cache(self, key: str) -> dict | None:
        if key in OpenMeteoClient._cache:
            cached_time, data = OpenMeteoClient._cache[key]
            if time.time() - cached_time < self._CACHE_TTL:
                return data
            del OpenMeteoClient._cache[key]
        return None

    def _set_cache(self, key: str, data: dict):
        OpenMeteoClient._cache[key] = (time.time(), data)

    def get_temperature_ensemble(self, lat: float, lon: float, days: int = 7) -> dict:
        cache_key = f"temp_ens_{lat:.4f}_{lon:.4f}"
        if (cached := self._check_cache(cache_key)) is not None:
            return cached

        if not self._rate_limit():
            return {}

        try:
            resp = self.session.get(
                "https://ensemble-api.open-meteo.com/v1/ensemble",
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "daily": "temperature_2m_max,temperature_2m_min",
                    "temperature_unit": "fahrenheit",
                    "forecast_days": min(days, 7),
                    "models": "icon_seamless,gfs_seamless,ecmwf_ifs025",
                },
                timeout=15,
            )

            if resp.status_code == 429:
                self._handle_429()
                return {}
            resp.raise_for_status()
            data = resp.json()
            self._set_cache(cache_key, data)
            return data

        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 429:
                self._handle_429()
            else:
                logger.error(f"Open-Meteo HTTP error: {e}")
            return {}
        except Exception as e:
            logger.error(f"Open-Meteo temp ensemble error: {e}")
            return {}

    def get_precipitation_ensemble(self, lat: float, lon: float, days: int = 7) -> dict:
        cache_key = f"precip_ens_{lat:.4f}_{lon:.4f}"
        if (cached := self._check_cache(cache_key)) is not None:
            return cached

        if not self._rate_limit():
            return {}

        try:
            resp = self.session.get(
                "https://ensemble-api.open-meteo.com/v1/ensemble",
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "daily": "precipitation_sum,snowfall_sum",
                    "precipitation_unit": "inch",
                    "forecast_days": min(days, 7),
                    "models": "icon_seamless,gfs_seamless,ecmwf_ifs025",
                },
                timeout=15,
            )

            if resp.status_code == 429:
                self._handle_429()
                return {}
            resp.raise_for_status()
            data = resp.json()
            self._set_cache(cache_key, data)
            return data

        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 429:
                self._handle_429()
            else:
                logger.error(f"Open-Meteo precip HTTP error: {e}")
            return {}
        except Exception as e:
            logger.error(f"Open-Meteo precip ensemble error: {e}")
            return {}

    def extract_ensemble_members(self, data: dict, variable: str, day_index: int = 0) -> list[float]:
        """Robust extraction for real Open-Meteo ensemble format."""
        daily = data.get("daily", {})
        if not daily:
            return []

        members = []
        for key, values in daily.items():
            if not key.startswith(variable) or "member" not in key:
                continue
            if isinstance(values, list) and day_index < len(values):
                val = values[day_index]
                if val is not None:
                    members.append(float(val))

        # Fallback to mean if no members found
        if not members:
            for key, values in daily.items():
                if key.startswith(variable) and isinstance(values, list) and day_index < len(values):
                    val = values[day_index]
                    if val is not None:
                        members.append(float(val))

        return members