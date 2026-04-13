# weather/ladder_engine.py
import math
import logging
from collections import defaultdict
from typing import List, Dict, Tuple

logger = logging.getLogger(__name__)


def norm_cdf(x: float, mu: float, sigma: float) -> float:
    """Pure Python analytical CDF - no scipy dependency."""
    if sigma < 0.5:
        sigma = 0.5
    z = (x - mu) / (sigma * math.sqrt(2))
    return 0.5 * (1 + math.erf(z))


def _detect_unit(text: str) -> str:
    """Detect temperature unit from question text."""
    import re
    if re.search(r'°\s*C\b', text):
        return "C"
    return "F"


def _c_to_f(val: float) -> float:
    return val * 9.0 / 5.0 + 32.0


def parse_bucket_range(text: str) -> Tuple[float | None, float | None]:
    """Parse bucket range from full Polymarket question text.
    Returns values converted to Fahrenheit (ensemble data is in F).

    Handles:
      "...between 52-53°F..."  -> (52, 53)
      "...62°F or higher..."   -> (62, None)
      "...20°C or below..."    -> (None, 36)  (converted to F)
      "...be 27°C on..."       -> (80.6, 80.6)
    """
    import re

    is_celsius = _detect_unit(text)  == "C"

    # "between 52-53°F" or "between 52-53°C"
    m = re.search(r'between\s+(\d+)[-–]\s*(\d+)\s*°', text, re.IGNORECASE)
    if m:
        lo, hi = float(m.group(1)), float(m.group(2))
        if is_celsius:
            lo, hi = _c_to_f(lo), _c_to_f(hi)
        return lo, hi

    # "62°F or higher" / "62°C or higher"
    m = re.search(r'(\d+)\s*°[fFcC]?\s*or\s*higher', text, re.IGNORECASE)
    if m:
        val = float(m.group(1))
        return _c_to_f(val) if is_celsius else val, None

    # "20°C or below" / "20°F or lower"
    m = re.search(r'(\d+)\s*°[fFcC]?\s*or\s*(?:below|lower)', text, re.IGNORECASE)
    if m:
        val = float(m.group(1))
        return None, _c_to_f(val) if is_celsius else val

    # "be 27°C on" (exact temperature)
    m = re.search(r'be\s+(\d+)\s*°[fFcC]?\s+on', text, re.IGNORECASE)
    if m:
        val = float(m.group(1))
        if is_celsius:
            val = _c_to_f(val)
        return val, val

    return None, None


def group_markets_into_ladders(markets: List[dict]) -> Dict[str, List[dict]]:
    """Group by city + date from title (works with real Gamma data)."""
    ladders = defaultdict(list)
    for m in markets:
        title = (m.get("title") or m.get("question", "")).lower()
        # Extract city and date
        if "highest temperature" not in title and "high temp" not in title:
            continue

        # Crude but effective city/date extraction
        parts = title.split(" in ")
        if len(parts) > 1:
            location_part = parts[1].split(" on ")[0].strip()
            date_part = parts[1].split(" on ")[-1].strip() if " on " in parts[1] else ""
            key = f"{location_part}|{date_part}"
            ladders[key].append(m)
    return dict(ladders)


def compute_ladder_probabilities(
    ladder_markets: List[dict],
    ensemble_mean: float,
    ensemble_std: float = 2.0
) -> Dict[str, float]:
    """Returns {condition_id: probability} for the ladder."""
    raw_probs = {}

    for m in ladder_markets:
        cid = m.get("condition_id") or m.get("id")
        # Gamma-parsed markets have "question" not "outcome" — extract bucket from question
        question = m.get("question", "")
        if not cid or not question:
            continue

        # Extract the bucket portion: "between 52-53°F", "62°F or higher", "be 27°C on", etc.
        lo, hi = parse_bucket_range(question)
        if lo is None and hi is None:
            continue

        if hi is None:        # >= lo
            p = 1.0 - norm_cdf(lo, ensemble_mean, ensemble_std)
        elif lo is None:      # < hi
            p = norm_cdf(hi, ensemble_mean, ensemble_std)
        else:
            p = norm_cdf(hi, ensemble_mean, ensemble_std) - norm_cdf(lo, ensemble_mean, ensemble_std)

        raw_probs[cid] = max(0.001, min(0.999, p))

    # Normalize (Polymarket buckets are mutually exclusive)
    total = sum(raw_probs.values())
    if total > 0.001:
        raw_probs = {cid: p / total for cid, p in raw_probs.items()}

    return raw_probs


def select_best_buckets(
    ladder_markets: List[dict],
    ladder_probs: Dict[str, float],
    max_bets_per_ladder: int = 3,
    min_edge: float = 0.03
) -> List[dict]:
    """Return top positive-EV legs."""
    candidates = []

    for m in ladder_markets:
        cid = m.get("condition_id") or m.get("id")
        if cid not in ladder_probs:
            continue

        model_p = ladder_probs[cid]
        price = float(m.get("yes_price") or m.get("price", 0))

        if not (0.02 <= price <= 0.25):   # cheap legs only
            continue

        edge = model_p - price
        if edge < min_edge:
            continue

        candidates.append({
            "market": m,
            "model_prob": model_p,
            "market_price": price,
            "edge": edge,
            "size_suggestion": round(50 * edge, 2)   # example dynamic sizing
        })

    candidates.sort(key=lambda x: x["edge"], reverse=True)
    return candidates[:max_bets_per_ladder]