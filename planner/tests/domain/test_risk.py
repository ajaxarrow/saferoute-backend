import pytest

from planner.domain.risk import assess, classify_rain, classify_snow, classify_wind
from planner.domain.types import RiskLevel as R
from planner.domain.types import WeatherSample


@pytest.mark.parametrize(
    "mph,expected",
    [(0, R.LOW), (24.9, R.LOW), (25, R.MODERATE), (34.9, R.MODERATE), (35, R.HIGH),
     (44.9, R.HIGH), (45, R.SEVERE), (54.9, R.SEVERE), (55, R.NO_TRAVEL), (80, R.NO_TRAVEL)],
)
def test_wind_boundaries(mph, expected):
    assert classify_wind(mph) == expected


@pytest.mark.parametrize(
    "in_hr,expected",
    [(0, R.LOW), (0.09, R.LOW), (0.10, R.MODERATE), (0.24, R.MODERATE), (0.25, R.HIGH),
     (0.49, R.HIGH), (0.50, R.SEVERE), (1.00, R.SEVERE), (1.01, R.NO_TRAVEL)],
)
def test_rain_boundaries(in_hr, expected):
    assert classify_rain(in_hr) == expected


@pytest.mark.parametrize(
    "in_hr,expected",
    [(0, R.LOW), (0.4, R.LOW), (0.5, R.MODERATE), (0.9, R.MODERATE), (1.0, R.HIGH),
     (1.9, R.HIGH), (2.0, R.SEVERE), (3.0, R.SEVERE), (3.1, R.NO_TRAVEL)],
)
def test_snow_boundaries(in_hr, expected):
    assert classify_snow(in_hr) == expected


@pytest.mark.parametrize(
    "wind,load,expected",
    [(56, 0, R.NO_TRAVEL), (55, 0, R.NO_TRAVEL),
     (50, 30_000, R.SEVERE), (50, 30_001, R.NO_TRAVEL),
     (40, 40_000, R.HIGH), (40, 40_001, R.SEVERE),
     (30, 80_000, R.MODERATE), (44.9, 40_001, R.SEVERE), (45, 30_001, R.NO_TRAVEL)],
)
def test_load_rules(wind, load, expected):
    assert assess(WeatherSample(wind, 0, 0), load).level == expected


def test_overall_is_worst_factor():
    result = assess(WeatherSample(wind_mph=5, rain_in_hr=0, snow_in_hr=1.5), 10_000)
    assert result.level == R.HIGH
    assert (result.wind, result.rain, result.snow) == (R.LOW, R.LOW, R.HIGH)


def test_drivers_mention_load_rule():
    result = assess(WeatherSample(wind_mph=47, rain_in_hr=0, snow_in_hr=0), 35_000)
    assert result.level == R.NO_TRAVEL
    assert any("35,000 lb" in d and "47" in d for d in result.drivers)


def test_calm_weather_has_no_drivers():
    assert assess(WeatherSample(3, 0, 0), 40_000).drivers == ()
