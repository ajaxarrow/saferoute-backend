from datetime import datetime, timezone

import pytest

from planner.domain.scoring import (
    Checkpoint,
    RouteSummary,
    explain,
    rank,
    segment_miles,
    summarize,
)
from planner.domain.types import LatLon, RiskAssessment, RiskLevel as R, WeatherSample

NOW = datetime(2026, 11, 10, tzinfo=timezone.utc)


def cp(index, mile, level, seg):
    risk = RiskAssessment(level, level, R.LOW, R.LOW, ())
    return Checkpoint(index, mile, LatLon(0, 0), NOW, WeatherSample(0, 0, 0), risk, seg)


def summary(severe=0.0, high=0.0, nt=0.0, avg=0.0, duration=3600.0, total=100.0):
    by = {lvl: 0.0 for lvl in R}
    by[R.SEVERE], by[R.HIGH], by[R.NO_TRAVEL] = severe, high, nt
    worst = R.NO_TRAVEL if nt else R.SEVERE if severe else R.HIGH if high else R.LOW
    return RouteSummary(total, duration, by, avg, worst)


def test_segment_miles_sum_and_halfway():
    assert segment_miles([0, 25, 50, 60]) == [12.5, 25, 17.5, 5]


def test_segment_miles_two_marks():
    assert segment_miles([0, 5]) == [2.5, 2.5]


def test_summarize_mile_weighted_average():
    s = summarize([cp(0, 0, R.LOW, 50), cp(1, 100, R.SEVERE, 50)], duration_s=7200)
    assert s.avg_risk == pytest.approx(1.5)
    assert s.total_miles == 100
    assert s.miles_by_level[R.SEVERE] == 50 and s.miles_by_level[R.LOW] == 50
    assert s.worst == R.SEVERE and s.duration_s == 7200


def test_rank_prefers_fewer_severe_over_time():
    ranked = rank({"fast": summary(severe=40, duration=3000), "safe": summary(severe=0, duration=9000)}, 5)
    assert ranked == ["safe", "fast"]


def test_rank_high_miles_tiebreak_when_severe_equal():
    ranked = rank({"a": summary(high=60), "b": summary(high=10, duration=9000)}, 5)
    assert ranked == ["b", "a"]


def test_rank_avg_risk_then_time():
    ranked = rank({"a": summary(avg=1.0, duration=100), "b": summary(avg=0.5, duration=900)}, 5)
    assert ranked == ["b", "a"]


def test_rank_bucket_makes_small_risk_difference_yield_to_time():
    ranked = rank({"slow": summary(severe=12, duration=9000), "fast": summary(severe=14, duration=3000)}, 5)
    assert ranked == ["fast", "slow"]


def test_rank_no_travel_loses_to_severe():
    ranked = rank({"nt": summary(nt=30), "sev": summary(severe=90)}, 5)
    assert ranked == ["sev", "nt"]


def test_explain_avoids_severe_and_reports_extra_time():
    s = {"fast": summary(severe=42, duration=3600), "safe": summary(severe=0, duration=3600 + 25 * 60)}
    assert explain("safe", s) == "Avoids 42 mi of Severe weather; 25 min longer than the fastest route."


def test_explain_fastest_and_clear():
    s = {"a": summary(duration=3000), "b": summary(duration=4000)}
    assert explain("a", s) == "Fastest route and clear of Severe or High weather."


def test_explain_no_travel_all_routes():
    s = {"a": summary(nt=10), "b": summary(nt=30)}
    assert "No Travel" in explain("a", s) and "delay" in explain("a", s)


def test_explain_single_route():
    assert explain("a", {"a": summary()}) == "Only one route was available."


def test_safest_id_ignores_travel_time():
    from planner.domain.scoring import safest_id

    s = {"fast": summary(severe=40, duration=100), "safe": summary(severe=0, duration=99_999)}
    assert safest_id(s, 5) == "safe"
