"""
City/station/grid mapping database.
Maps city names to NWS grid points, Weather Underground stations, and coordinates.
"""

LOCATIONS = {
    "new york": {
        "lat": 40.7128, "lon": -74.0060,
        "nws_office": "OKX", "nws_grid_x": 33, "nws_grid_y": 37,
        "nws_station": "KNYC",
        "aliases": ["nyc", "new york city", "manhattan"],
        "resolution_points": {
            "central_park": {"lat": 40.7829, "lon": -73.9654, "station": "KNYC"},
        },
    },
    "los angeles": {
        "lat": 34.0522, "lon": -118.2437,
        "nws_office": "LOX", "nws_grid_x": 154, "nws_grid_y": 44,
        "nws_station": "KLAX",
        "aliases": ["la"],
        "resolution_points": {
            "lax": {"lat": 33.9425, "lon": -118.4081, "station": "KLAX"},
        },
    },
    "chicago": {
        "lat": 41.8781, "lon": -87.6298,
        "nws_office": "LOT", "nws_grid_x": 76, "nws_grid_y": 73,
        "nws_station": "KORD",
        "aliases": [],
        "resolution_points": {
            "ohare": {"lat": 41.9742, "lon": -87.9073, "station": "KORD"},
            "midway": {"lat": 41.7868, "lon": -87.7522, "station": "KMDW"},
        },
    },
    "houston": {
        "lat": 29.7604, "lon": -95.3698,
        "nws_office": "HGX", "nws_grid_x": 65, "nws_grid_y": 97,
        "nws_station": "KHOU",
        "aliases": [],
        "resolution_points": {
            "hobby": {"lat": 29.6454, "lon": -95.2789, "station": "KHOU"},
            "bush": {"lat": 29.9902, "lon": -95.3368, "station": "KIAH"},
        },
    },
    "phoenix": {
        "lat": 33.4484, "lon": -112.0740,
        "nws_office": "PSR", "nws_grid_x": 159, "nws_grid_y": 59,
        "nws_station": "KPHX",
        "aliases": [],
        "resolution_points": {},
    },
    "miami": {
        "lat": 25.7617, "lon": -80.1918,
        "nws_office": "MFL", "nws_grid_x": 109, "nws_grid_y": 50,
        "nws_station": "KMIA",
        "aliases": [],
        "resolution_points": {},
    },
    "denver": {
        "lat": 39.7392, "lon": -104.9903,
        "nws_office": "BOU", "nws_grid_x": 62, "nws_grid_y": 60,
        "nws_station": "KDEN",
        "aliases": [],
        "resolution_points": {},
    },
    "seattle": {
        "lat": 47.6062, "lon": -122.3321,
        "nws_office": "SEW", "nws_grid_x": 124, "nws_grid_y": 67,
        "nws_station": "KSEA",
        "aliases": [],
        "resolution_points": {},
    },
    "atlanta": {
        "lat": 33.7490, "lon": -84.3880,
        "nws_office": "FFC", "nws_grid_x": 52, "nws_grid_y": 88,
        "nws_station": "KATL",
        "aliases": ["atl"],
        "resolution_points": {},
    },
    "boston": {
        "lat": 42.3601, "lon": -71.0589,
        "nws_office": "BOX", "nws_grid_x": 71, "nws_grid_y": 90,
        "nws_station": "KBOS",
        "aliases": [],
        "resolution_points": {},
    },
    "dallas": {
        "lat": 32.7767, "lon": -96.7970,
        "nws_office": "FWD", "nws_grid_x": 79, "nws_grid_y": 108,
        "nws_station": "KDFW",
        "aliases": ["dfw"],
        "resolution_points": {},
    },
    "san francisco": {
        "lat": 37.7749, "lon": -122.4194,
        "nws_office": "MTR", "nws_grid_x": 85, "nws_grid_y": 105,
        "nws_station": "KSFO",
        "aliases": ["sf"],
        "resolution_points": {},
    },
    "washington": {
        "lat": 38.9072, "lon": -77.0369,
        "nws_office": "LWX", "nws_grid_x": 97, "nws_grid_y": 71,
        "nws_station": "KDCA",
        "aliases": ["dc", "washington dc"],
        "resolution_points": {},
    },
    "minneapolis": {
        "lat": 44.9778, "lon": -93.2650,
        "nws_office": "MPX", "nws_grid_x": 107, "nws_grid_y": 71,
        "nws_station": "KMSP",
        "aliases": [],
        "resolution_points": {},
    },
    "detroit": {
        "lat": 42.3314, "lon": -83.0458,
        "nws_office": "DTX", "nws_grid_x": 65, "nws_grid_y": 33,
        "nws_station": "KDTW",
        "aliases": [],
        "resolution_points": {},
    },
    "orlando": {
        "lat": 28.5383, "lon": -81.3792,
        "nws_office": "MLB", "nws_grid_x": 25, "nws_grid_y": 69,
        "nws_station": "KMCO",
        "aliases": [],
        "resolution_points": {},
    },
    "tampa": {
        "lat": 27.9506, "lon": -82.4572,
        "nws_office": "TBW", "nws_grid_x": 51, "nws_grid_y": 41,
        "nws_station": "KTPA",
        "aliases": [],
        "resolution_points": {},
    },
    "las vegas": {
        "lat": 36.1699, "lon": -115.1398,
        "nws_office": "VEF", "nws_grid_x": 122, "nws_grid_y": 96,
        "nws_station": "KLAS",
        "aliases": [],
        "resolution_points": {},
    },
    "portland": {
        "lat": 45.5152, "lon": -122.6784,
        "nws_office": "PQR", "nws_grid_x": 112, "nws_grid_y": 103,
        "nws_station": "KPDX",
        "aliases": [],
        "resolution_points": {},
    },
    "charlotte": {
        "lat": 35.2271, "lon": -80.8431,
        "nws_office": "GSP", "nws_grid_x": 116, "nws_grid_y": 66,
        "nws_station": "KCLT",
        "aliases": [],
        "resolution_points": {},
    },
    "nashville": {
        "lat": 36.1627, "lon": -86.7816,
        "nws_office": "OHX", "nws_grid_x": 49, "nws_grid_y": 51,
        "nws_station": "KBNA",
        "aliases": [],
        "resolution_points": {},
    },
    "st louis": {
        "lat": 38.6270, "lon": -90.1994,
        "nws_office": "LSX", "nws_grid_x": 85, "nws_grid_y": 74,
        "nws_station": "KSTL",
        "aliases": ["saint louis"],
        "resolution_points": {},
    },
    "philadelphia": {
        "lat": 39.9526, "lon": -75.1652,
        "nws_office": "PHI", "nws_grid_x": 49, "nws_grid_y": 75,
        "nws_station": "KPHL",
        "aliases": ["philly"],
        "resolution_points": {},
    },
    "london": {
        "lat": 51.5074, "lon": -0.1278,
        "nws_office": None, "nws_grid_x": None, "nws_grid_y": None,
        "nws_station": None,
        "aliases": [],
        "resolution_points": {
            "city_airport": {"lat": 51.5053, "lon": 0.0553, "station": "EGLC"},
            "heathrow": {"lat": 51.4700, "lon": -0.4543, "station": "EGLL"},
        },
    },
    # International cities on Polymarket
    "amsterdam": {"lat": 52.3676, "lon": 4.9041, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "ankara": {"lat": 39.9334, "lon": 32.8597, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "buenos aires": {"lat": -34.6037, "lon": -58.3816, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "busan": {"lat": 35.1796, "lon": 129.0756, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "cape town": {"lat": -33.9249, "lon": 18.4241, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "chengdu": {"lat": 30.5728, "lon": 104.0668, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "chongqing": {"lat": 29.4316, "lon": 106.9123, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "helsinki": {"lat": 60.1699, "lon": 24.9384, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "istanbul": {"lat": 41.0082, "lon": 28.9784, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "jakarta": {"lat": -6.2088, "lon": 106.8456, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "kuala lumpur": {"lat": 3.1390, "lon": 101.6869, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": ["kl"], "resolution_points": {}},
    "lagos": {"lat": 6.5244, "lon": 3.3792, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "lucknow": {"lat": 26.8467, "lon": 80.9462, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "madrid": {"lat": 40.4168, "lon": -3.7038, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "mexico city": {"lat": 19.4326, "lon": -99.1332, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "milan": {"lat": 45.4642, "lon": 9.1900, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "moscow": {"lat": 55.7558, "lon": 37.6173, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "munich": {"lat": 48.1351, "lon": 11.5820, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "paris": {"lat": 48.8566, "lon": 2.3522, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "sao paulo": {"lat": -23.5505, "lon": -46.6333, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "shenzhen": {"lat": 22.5431, "lon": 114.0579, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "singapore": {"lat": 1.3521, "lon": 103.8198, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "tel aviv": {"lat": 32.0853, "lon": 34.7818, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "warsaw": {"lat": 52.2297, "lon": 21.0122, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "wellington": {"lat": -41.2865, "lon": 174.7762, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "wuhan": {"lat": 30.5928, "lon": 114.3055, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "jeddah": {"lat": 21.4858, "lon": 39.1925, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
    "new york city": {"lat": 40.7128, "lon": -74.0060, "nws_office": "OKX", "nws_grid_x": 33, "nws_grid_y": 37, "nws_station": "KNYC", "aliases": ["nyc"], "resolution_points": {}},
    "panama city": {"lat": 8.9824, "lon": -79.5199, "nws_office": None, "nws_grid_x": None, "nws_grid_y": None, "nws_station": None, "aliases": [], "resolution_points": {}},
}

# Build reverse lookup: alias -> canonical name
_ALIAS_MAP: dict[str, str] = {}
for city, info in LOCATIONS.items():
    _ALIAS_MAP[city] = city
    for alias in info.get("aliases", []):
        _ALIAS_MAP[alias.lower()] = city


def lookup_location(name: str) -> dict | None:
    """Look up a location by name or alias. Returns the location dict or None."""
    name_lower = name.lower().strip()
    for key in _ALIAS_MAP:
        if key in name_lower:
            canonical = _ALIAS_MAP[key]
            return LOCATIONS[canonical]
    return None


def get_coords(name: str) -> tuple[float, float] | None:
    loc = lookup_location(name)
    if loc:
        return (loc["lat"], loc["lon"])
    return None


def get_nws_grid(name: str) -> tuple[str, int, int] | None:
    """Returns (office, grid_x, grid_y) or None if not a US city."""
    loc = lookup_location(name)
    if loc and loc.get("nws_office"):
        return (loc["nws_office"], loc["nws_grid_x"], loc["nws_grid_y"])
    return None


_geocode_cache: dict[str, tuple[float, float] | None] = {}


def geocode_location(location: str) -> tuple[float, float] | None:
    """Convert location string to coordinates. Uses local DB then Open-Meteo fallback."""
    if not location:
        return None
    location_lower = location.lower().strip()

    if location_lower in _geocode_cache:
        return _geocode_cache[location_lower]

    coords = get_coords(location)
    if coords:
        _geocode_cache[location_lower] = coords
        return coords

    # Fallback: Open-Meteo geocoding API
    try:
        import requests
        import logging
        resp = requests.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": location, "count": 1},
            timeout=10,
        )
        resp.raise_for_status()
        results = resp.json().get("results", [])
        if results:
            coords = (results[0]["latitude"], results[0]["longitude"])
            _geocode_cache[location_lower] = coords
            return coords
    except Exception:
        pass

    _geocode_cache[location_lower] = None
    return None
