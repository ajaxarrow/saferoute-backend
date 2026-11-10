"""Weather risk classification with load-weight adjustments.

Each condition is a threshold table: adding a new weather factor means adding
one table and one line in `assess`.
"""
from bisect import bisect_right
from dataclasses import dataclass

from .types import RiskAssessment, RiskLevel, WeatherSample

LEVELS = tuple(RiskLevel)  # LOW … NO_TRAVEL, indexable by band number


@dataclass(frozen=True)
class ThresholdTable:
    """Four ascending bounds splitting values into five bands.

    A value equal to a bound belongs to the band above it (lower bound
    inclusive), except that when `top_inclusive` is set a value equal to the
    last bound stays in SEVERE (the brief says rain/snow "> 1.00" / "> 3.0"
    is No Travel).
    """

    bounds: tuple[float, float, float, float]
    top_inclusive: bool = False

    def classify(self, value: float) -> RiskLevel:
        band = bisect_right(self.bounds, value)
        if self.top_inclusive and value == self.bounds[-1]:
            band -= 1
        return LEVELS[band]


WIND_MPH = ThresholdTable((25, 35, 45, 55))
RAIN_IN_HR = ThresholdTable((0.10, 0.25, 0.50, 1.00), top_inclusive=True)
SNOW_IN_HR = ThresholdTable((0.5, 1.0, 2.0, 3.0), top_inclusive=True)

HEAVY_LOAD_LB = 30_000  # >30,000 lb: wind 45–54 mph is No Travel
VERY_HEAVY_LOAD_LB = 40_000  # >40,000 lb: wind 35–44 mph is Severe


def classify_wind(mph: float) -> RiskLevel:
    return WIND_MPH.classify(mph)


def classify_rain(in_hr: float) -> RiskLevel:
    return RAIN_IN_HR.classify(in_hr)


def classify_snow(in_hr: float) -> RiskLevel:
    return SNOW_IN_HR.classify(in_hr)


def _apply_load_rules(mph: float, level: RiskLevel, load_lb: int) -> tuple[RiskLevel, str | None]:
    if mph >= 55:
        return level, None  # already No Travel for any load
    if mph >= 45 and load_lb > HEAVY_LOAD_LB:
        return RiskLevel.NO_TRAVEL, f"Wind {mph:.0f} mph with {load_lb:,} lb load (over {HEAVY_LOAD_LB:,} lb)"
    if mph >= 35 and load_lb > VERY_HEAVY_LOAD_LB:
        return max(level, RiskLevel.SEVERE), (
            f"Wind {mph:.0f} mph with {load_lb:,} lb load (over {VERY_HEAVY_LOAD_LB:,} lb)"
        )
    return level, None


def assess(sample: WeatherSample, load_lb: int) -> RiskAssessment:
    wind = classify_wind(sample.wind_mph)
    wind, load_note = _apply_load_rules(sample.wind_mph, wind, load_lb)
    rain = classify_rain(sample.rain_in_hr)
    snow = classify_snow(sample.snow_in_hr)

    drivers: list[str] = []
    if load_note:
        drivers.append(load_note)
    elif wind >= RiskLevel.MODERATE:
        drivers.append(f"Wind {sample.wind_mph:.0f} mph")
    if rain >= RiskLevel.MODERATE:
        drivers.append(f"Rain {sample.rain_in_hr:.2f} in/hr")
    if snow >= RiskLevel.MODERATE:
        drivers.append(f"Snow {sample.snow_in_hr:.1f} in/hr")

    return RiskAssessment(
        level=max(wind, rain, snow), wind=wind, rain=rain, snow=snow, drivers=tuple(drivers)
    )
