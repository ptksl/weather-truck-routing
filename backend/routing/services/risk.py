"""Weather risk rules from the assessment brief.

Thresholds (lower bound inclusive, upper bound exclusive, except the "No Travel" bands for rain and
snow, which start strictly above 1.00 and 3.0 in/hr as written in the brief):

    Condition  Low        Moderate    High        Severe      No Travel
    Wind       <25 mph    25-34       35-44       45-54       >=55 mph
    Rain       <0.10 in   0.10-0.25   0.25-0.50   0.50-1.00   >1.00 in/hr
    Snow       <0.5 in    0.5-1.0     1.0-2.0     2.0-3.0     >3.0 in/hr

Load rules (applied on top of the weather level):
    wind >= 55 mph                    -> No Travel for any load
    wind 45-54 mph and load > 30,000 lb -> No Travel
    wind 35-44 mph and load > 40,000 lb -> Severe
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum


class Risk(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return self.name.replace("_", " ").title()

    @property
    def key(self) -> str:
        return self.name.lower()


# Lower bounds of Moderate, High, Severe, No Travel.
WIND_BANDS_MPH = (25.0, 35.0, 45.0, 55.0)
RAIN_BANDS_IN_HR = (0.10, 0.25, 0.50, 1.00)
SNOW_BANDS_IN_HR = (0.5, 1.0, 2.0, 3.0)


def _band_level(value: float, bands: tuple[float, float, float, float], strict_top: bool) -> Risk:
    moderate, high, severe, no_travel = bands
    if (value > no_travel) if strict_top else (value >= no_travel):
        return Risk.NO_TRAVEL
    if value >= severe:
        return Risk.SEVERE
    if value >= high:
        return Risk.HIGH
    if value >= moderate:
        return Risk.MODERATE
    return Risk.LOW


def wind_level(mph: float) -> Risk:
    return _band_level(mph, WIND_BANDS_MPH, strict_top=False)


def rain_level(in_per_hr: float) -> Risk:
    return _band_level(in_per_hr, RAIN_BANDS_IN_HR, strict_top=True)


def snow_level(in_per_hr: float) -> Risk:
    return _band_level(in_per_hr, SNOW_BANDS_IN_HR, strict_top=True)


def load_level(wind_mph: float, load_lb: float) -> Risk:
    """The minimum level the load rules force for this wind and load."""
    if wind_mph >= 55:
        return Risk.NO_TRAVEL
    if wind_mph >= 45 and load_lb > 30_000:
        return Risk.NO_TRAVEL
    if wind_mph >= 35 and load_lb > 40_000:
        return Risk.SEVERE
    return Risk.LOW


@dataclass(frozen=True)
class Assessment:
    level: Risk
    reasons: tuple[str, ...]  # which factors set the final level, e.g. ("wind", "load")


def assess(wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float) -> Assessment:
    """Overall level = the worst of wind, rain, snow and the load rules."""
    factors = {
        "wind": wind_level(wind_mph),
        "rain": rain_level(rain_in_hr),
        "snow": snow_level(snow_in_hr),
        "load": load_level(wind_mph, load_lb),
    }
    level = max(factors.values())
    reasons = tuple(name for name, lvl in factors.items() if lvl == level and lvl > Risk.LOW)
    return Assessment(level=level, reasons=reasons)


def _interp(value: float, bands: tuple[float, float, float, float]) -> float:
    """Map a reading onto a continuous 0-4 scale whose integer part equals the band level."""
    points = (0.0, *bands)
    if value <= 0:
        return 0.0
    for i in range(1, len(points)):
        if value < points[i]:
            lo, hi = points[i - 1], points[i]
            return (i - 1) + (value - lo) / (hi - lo)
    return 4.0


def risk_score(wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float) -> float:
    """Continuous 0-4 risk used to colour the heatmap smoothly. Never below the discrete level."""
    score = max(
        _interp(wind_mph, WIND_BANDS_MPH),
        _interp(rain_in_hr, RAIN_BANDS_IN_HR),
        _interp(snow_in_hr, SNOW_BANDS_IN_HR),
    )
    level = assess(wind_mph, rain_in_hr, snow_in_hr, load_lb).level
    return round(min(4.0, max(score, float(level))), 2)
