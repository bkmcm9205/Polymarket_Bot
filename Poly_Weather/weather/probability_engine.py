"""
Converts forecast data into market probabilities.
CDF-based with dual confidence scoring (forecast + resolution match).
"""
import logging
import numpy as np
from datetime import datetime, timezone, timedelta
from weather.forecast_ensemble import ForecastEnsemble
from weather.resolution_matcher import (
    parse_resolution_source,
    match_resolution_to_forecast_coords,
    ResolutionSource,
)
from weather.location_db import geocode_location

logger = logging.getLogger(__name__)

# Power-curve calibration factors by lead time (days)
CALIBRATION_FACTORS = {
    0: 0.98,
    1: 0.95,
    2: 0.92,
    3: 0.88,
    5: 0.80,
    7: 0.72,
    10: 0.60,
    14: 0.50,
}


def get_calibration_factor(days_ahead: int) -> float:
    if days_ahead <= 0:
        return CALIBRATION_FACTORS[0]
    if days_ahead >= 14:
        return CALIBRATION_FACTORS[14]
    keys = sorted(CALIBRATION_FACTORS.keys())
    for i in range(len(keys) - 1):
        if keys[i] <= days_ahead <= keys[i + 1]:
            frac = (days_ahead - keys[i]) / (keys[i + 1] - keys[i])
            return (
                CALIBRATION_FACTORS[keys[i]] * (1 - frac)
                + CALIBRATION_FACTORS[keys[i + 1]] * frac
            )
    return 0.50


def power_calibrate(raw_prob: float, cal_factor: float) -> float:
    """Preserves extreme probabilities while compressing weak signals."""
    if raw_prob > 0.5:
        return 1.0 - (1.0 - raw_prob) ** cal_factor
    elif raw_prob < 0.5:
        return raw_prob ** cal_factor
    return 0.5


class ProbabilityEngine:
    def __init__(self):
        self.ensemble = ForecastEnsemble()

    def estimate_market_probability(
        self,
        market: dict,
        market_price: float = 0.5,
    ) -> tuple[float, float, float, dict]:
        """Master probability estimation.

        Returns: (probability, forecast_confidence, resolution_confidence, details)
        """
        weather_type = market.get("weather_type", "")
        location = market.get("location")
        threshold = market.get("threshold")
        description = market.get("description", "")
        days = market.get("days_to_resolution", 7)

        # Parse resolution source
        resolution = parse_resolution_source(description)

        # Get best coordinates matching resolution source
        lat, lon, res_confidence = match_resolution_to_forecast_coords(
            resolution, location
        )

        # Calculate target date
        target_date = (
            datetime.now(timezone.utc) + timedelta(days=max(0, days))
        ).strftime("%Y-%m-%d")

        details = {
            "weather_type": weather_type,
            "location": location,
            "threshold": threshold,
            "days_to_resolution": days,
            "target_date": target_date,
            "resolution_source": resolution.source_name,
            "resolution_type": resolution.source_type,
            "forecast_lat": lat,
            "forecast_lon": lon,
        }

        if weather_type in ("temperature", "heat_record", "cold_record"):
            return self._estimate_temperature(
                lat, lon, location, threshold, days, target_date,
                weather_type, market_price, res_confidence, details,
            )
        elif weather_type in ("precipitation", "snowfall"):
            return self._estimate_precipitation(
                lat, lon, location, threshold, days, target_date,
                weather_type, market_price, res_confidence, details,
            )
        elif weather_type in ("hurricane", "tropical_storm"):
            # Market-anchored with seasonal prior
            return self._estimate_hurricane(
                market_price, days, res_confidence, details,
            )
        else:
            # Unknown type — no edge
            return market_price, 0.3, res_confidence, details

    def _estimate_temperature(
        self,
        lat: float, lon: float,
        location: str | None,
        threshold: dict | None,
        days: int,
        target_date: str,
        weather_type: str,
        market_price: float,
        res_confidence: float,
        details: dict,
    ) -> tuple[float, float, float, dict]:
        thresh_val = threshold["value"] if threshold else 100
        thresh_unit = threshold.get("unit", "F") if threshold else "F"
        thresh_type = threshold.get("type", "temperature") if threshold else "temperature"
        above = weather_type != "cold_record"

        # Open-Meteo returns Fahrenheit; convert Celsius to F using local vars only
        low_f_converted = threshold.get("low") if threshold else None
        high_f_converted = threshold.get("high") if threshold else None
        if thresh_unit == "C":
            thresh_val = thresh_val * 9.0 / 5.0 + 32.0
            if low_f_converted is not None:
                low_f_converted = low_f_converted * 9.0 / 5.0 + 32.0
            if high_f_converted is not None:
                high_f_converted = high_f_converted * 9.0 / 5.0 + 32.0

        forecast = self.ensemble.get_temperature_forecast(
            lat, lon, target_date, location,
        )

        members = forecast.get("all_members", [])
        if not members:
            return market_price, 0.2, res_confidence, details

        # Branch on threshold type
        if thresh_type == "temperature_range" and threshold:
            # "between X-Y" markets: P(low <= temp <= high)
            low_f = low_f_converted
            high_f = high_f_converted
            raw_prob, ensemble_confidence = self.ensemble.compute_range_probability(
                members, low_f, high_f,
            )
        elif thresh_type == "temperature_exact" and threshold:
            # "be X degrees" markets: P(X-0.5 <= temp <= X+0.5)
            raw_prob, ensemble_confidence = self.ensemble.compute_range_probability(
                members, thresh_val - 0.5, thresh_val + 0.5,
            )
        else:
            # Directional markets: P(temp > X) or P(temp < X)
            raw_prob, ensemble_confidence = self.ensemble.compute_exceedance_probability(
                members, thresh_val, above=above,
            )

        # Power-curve calibration
        cal_factor = get_calibration_factor(days)
        calibrated = power_calibrate(raw_prob, cal_factor)

        # Ensemble spread penalty: compress toward 0.5 when signal is weak
        ensemble_std = float(np.std(members)) if len(members) > 1 else 0
        dist_from_threshold = abs(float(np.mean(members)) - thresh_val)
        if ensemble_std > 0:
            signal_noise = dist_from_threshold / ensemble_std
            if signal_noise < 2.0:  # weak signal relative to spread
                calibrated = 0.5 + (calibrated - 0.5) * min(1.0, signal_noise / 2.0)

        # Hard cap: never let model be fully certain
        calibrated = min(0.95, max(0.05, calibrated))

        # NWS cross-check for insurance-grade confidence
        nws_agrees = True
        nws_high = forecast.get("nws_high")
        if nws_high is not None:
            if above and nws_high < thresh_val:
                nws_agrees = False
            elif not above and forecast.get("nws_low") is not None:
                if forecast["nws_low"] > thresh_val:
                    nws_agrees = False

        details.update({
            "raw_probability": raw_prob,
            "calibrated_probability": calibrated,
            "calibration_factor": cal_factor,
            "ensemble_count": len(members),
            "ensemble_mean": float(np.mean(members)),
            "ensemble_std": float(np.std(members)) if len(members) > 1 else 0,
            "ensemble_min": float(np.min(members)),
            "ensemble_max": float(np.max(members)),
            "nws_high": nws_high,
            "nws_low": forecast.get("nws_low"),
            "nws_agrees": nws_agrees,
            "threshold": thresh_val,
            "above": above,
        })

        # Boost confidence if NWS agrees
        forecast_confidence = ensemble_confidence
        if nws_agrees and nws_high is not None:
            forecast_confidence = min(0.95, forecast_confidence + 0.10)
        elif not nws_agrees:
            forecast_confidence = max(0.30, forecast_confidence - 0.15)

        logger.info(
            f"Temp: {location} {'>' if above else '<'} {thresh_val}F "
            f"prob={calibrated:.3f} conf={forecast_confidence:.2f} "
            f"res_conf={res_confidence:.2f} nws={'Y' if nws_agrees else 'N'}"
        )

        return calibrated, forecast_confidence, res_confidence, details

    def _estimate_precipitation(
        self,
        lat: float, lon: float,
        location: str | None,
        threshold: dict | None,
        days: int,
        target_date: str,
        weather_type: str,
        market_price: float,
        res_confidence: float,
        details: dict,
    ) -> tuple[float, float, float, dict]:
        thresh_val = threshold["value"] if threshold else 1.0

        forecast = self.ensemble.get_precipitation_forecast(
            lat, lon, target_date, location,
        )

        if weather_type == "snowfall":
            members = forecast.get("ensemble_snow", [])
        else:
            members = forecast.get("all_precip_members", [])

        if not members:
            return market_price, 0.2, res_confidence, details

        raw_prob, ensemble_confidence = self.ensemble.compute_exceedance_probability(
            members, thresh_val, above=True,
        )

        cal_factor = get_calibration_factor(days)
        calibrated = power_calibrate(raw_prob, cal_factor)

        details.update({
            "raw_probability": raw_prob,
            "calibrated_probability": calibrated,
            "ensemble_count": len(members),
            "ensemble_mean": float(np.mean(members)),
            "ensemble_std": float(np.std(members)) if len(members) > 1 else 0,
            "threshold": thresh_val,
        })

        return calibrated, ensemble_confidence, res_confidence, details

    def _estimate_hurricane(
        self,
        market_price: float,
        days: int,
        res_confidence: float,
        details: dict,
    ) -> tuple[float, float, float, dict]:
        month = datetime.now().month
        if month in (8, 9, 10):
            base_prob = 0.60
        elif month in (6, 7, 11):
            base_prob = 0.30
        else:
            base_prob = 0.05

        # Market-anchored: 70% market, 30% seasonal prior
        blended = 0.70 * market_price + 0.30 * base_prob
        details["base_rate"] = base_prob
        details["blended"] = blended

        return blended, 0.40, res_confidence, details
