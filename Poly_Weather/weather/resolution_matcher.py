"""
Parse Polymarket market descriptions to identify exact resolution data source.
Critical for matching our forecast data to the source the market actually resolves against.
"""
import re
import logging
from dataclasses import dataclass
from weather.location_db import lookup_location, get_coords

logger = logging.getLogger(__name__)


@dataclass
class ResolutionSource:
    source_type: str          # "noaa", "nws", "weather_underground", "accuweather", "unknown"
    source_name: str          # Human-readable, e.g. "NOAA Central Park"
    station_id: str | None    # e.g. "KNYC", "EGLC"
    lat: float | None
    lon: float | None
    confidence: float         # 0-1, how confident we are in the match


# Known resolution source patterns from Polymarket weather market descriptions
_RESOLUTION_PATTERNS = [
    # NOAA-based
    (r"NOAA\s+(?:data\s+(?:for|from)\s+)?(.+?)(?:\s+station|\s+data|\.|\,|$)",
     "noaa"),
    (r"National\s+Weather\s+Service\s+(?:data\s+(?:for|from)\s+)?(.+?)(?:\.|,|$)",
     "nws"),
    (r"(?:according\s+to|based\s+on|per)\s+NOAA\s+(.+?)(?:\s+data|\.|,|$)",
     "noaa"),

    # Weather Underground
    (r"Weather\s+Underground\s+[-–—]?\s*(.+?)(?:\s+station|\s+data|\.|,|$)",
     "weather_underground"),
    (r"Weather\s+Underground.+?(?:station|data).+?(?:at|for|from)\s+(.+?)(?:\.|,|$)",
     "weather_underground"),
    (r"wunderground.+?(.+?)(?:\s+station|\.|,|$)",
     "weather_underground"),

    # AccuWeather
    (r"AccuWeather\s+(?:data\s+(?:for|from)\s+)?(.+?)(?:\.|,|$)",
     "accuweather"),

    # Generic official source
    (r"official\s+(?:weather\s+)?(?:data|records?)\s+(?:for|from|at)\s+(.+?)(?:\.|,|$)",
     "noaa"),
]

# Known station name → ID mappings
_STATION_MAP = {
    "central park": ("KNYC", 40.7829, -73.9654),
    "jfk": ("KJFK", 40.6413, -73.7781),
    "laguardia": ("KLGA", 40.7772, -73.8726),
    "hobby airport": ("KHOU", 29.6454, -95.2789),
    "william p. hobby": ("KHOU", 29.6454, -95.2789),
    "bush intercontinental": ("KIAH", 29.9902, -95.3368),
    "o'hare": ("KORD", 41.9742, -87.9073),
    "ohare": ("KORD", 41.9742, -87.9073),
    "midway": ("KMDW", 41.7868, -87.7522),
    "london city airport": ("EGLC", 51.5053, 0.0553),
    "heathrow": ("EGLL", 51.4700, -0.4543),
    "lax": ("KLAX", 33.9425, -118.4081),
    "sky harbor": ("KPHX", 33.4373, -112.0078),
    "denver international": ("KDEN", 39.8561, -104.6737),
    "miami international": ("KMIA", 25.7959, -80.2870),
    "logan": ("KBOS", 42.3656, -71.0096),
    "seatac": ("KSEA", 47.4502, -122.3088),
    "dfw": ("KDFW", 32.8998, -97.0403),
    "hartsfield": ("KATL", 33.6407, -84.4277),
}


def parse_resolution_source(description: str) -> ResolutionSource:
    """Parse a market description to identify the resolution data source."""
    if not description:
        return ResolutionSource("unknown", "", None, None, None, 0.2)

    desc_lower = description.lower()

    # Try pattern matching
    for pattern, source_type in _RESOLUTION_PATTERNS:
        match = re.search(pattern, description, re.IGNORECASE)
        if match:
            source_name = match.group(1).strip()
            station_id, lat, lon = _resolve_station(source_name)
            confidence = 0.85 if station_id else 0.60
            return ResolutionSource(
                source_type=source_type,
                source_name=source_name,
                station_id=station_id,
                lat=lat,
                lon=lon,
                confidence=confidence,
            )

    # Fallback: check for known station names directly in text
    for station_name, (sid, lat, lon) in _STATION_MAP.items():
        if station_name in desc_lower:
            source_type = "noaa" if sid.startswith("K") else "weather_underground"
            return ResolutionSource(
                source_type=source_type,
                source_name=station_name.title(),
                station_id=sid,
                lat=lat,
                lon=lon,
                confidence=0.75,
            )

    # Check for generic NOAA/NWS mention without specific station
    if "noaa" in desc_lower or "national weather service" in desc_lower:
        return ResolutionSource("noaa", "NOAA (generic)", None, None, None, 0.40)
    if "weather underground" in desc_lower or "wunderground" in desc_lower:
        return ResolutionSource("weather_underground", "Weather Underground (generic)", None, None, None, 0.40)
    if "accuweather" in desc_lower:
        return ResolutionSource("accuweather", "AccuWeather (generic)", None, None, None, 0.35)

    return ResolutionSource("unknown", "", None, None, None, 0.20)


def _resolve_station(source_name: str) -> tuple[str | None, float | None, float | None]:
    """Resolve a source name string to a station ID and coordinates."""
    name_lower = source_name.lower().strip()

    # Check direct station map
    for station_name, (sid, lat, lon) in _STATION_MAP.items():
        if station_name in name_lower:
            return sid, lat, lon

    # Check location DB
    loc = lookup_location(source_name)
    if loc and loc.get("nws_station"):
        return loc["nws_station"], loc["lat"], loc["lon"]

    # Check resolution points in location DB
    for city_info in __import__('weather.location_db', fromlist=['LOCATIONS']).LOCATIONS.values():
        for rp_name, rp_info in city_info.get("resolution_points", {}).items():
            if rp_name in name_lower:
                return rp_info.get("station"), rp_info["lat"], rp_info["lon"]

    return None, None, None


def match_resolution_to_forecast_coords(
    resolution: ResolutionSource,
    market_location: str | None,
) -> tuple[float, float, float]:
    """Get the best forecast coordinates that match the resolution source.

    Returns: (lat, lon, resolution_confidence)
    """
    # Best case: resolution source has exact coordinates
    if resolution.lat is not None and resolution.lon is not None:
        return resolution.lat, resolution.lon, resolution.confidence

    # Fall back to market location
    if market_location:
        coords = get_coords(market_location)
        if coords:
            # Lower confidence since we're using city center, not resolution station
            return coords[0], coords[1], min(resolution.confidence, 0.50)

    # Last resort
    return 40.7128, -74.0060, 0.20  # NYC default, very low confidence
