"""Checkpoint model, route summaries and route ranking."""
from dataclasses import dataclass
from datetime import datetime
from typing import Mapping, Sequence

from .types import LatLon, RiskAssessment, RiskLevel, WeatherSample


@dataclass(frozen=True)
class Checkpoint:
    index: int
    mile: float
    location: LatLon
    eta: datetime
    weather: WeatherSample
    risk: RiskAssessment
    segment_miles: float  # stretch of road this checkpoint stands for


@dataclass(frozen=True)
class RouteSummary:
    total_miles: float
    duration_s: float
    miles_by_level: dict[RiskLevel, float]
    avg_risk: float  # mile-weighted mean of RiskLevel values
    worst: RiskLevel


def segment_miles(marks: Sequence[float]) -> list[float]:
    """Each mark owns the road halfway to its neighbours; the ends own up to the route ends."""
    if len(marks) == 1:
        return [0.0]
    mids = [(a + b) / 2 for a, b in zip(marks, marks[1:])]
    starts = [marks[0], *mids]
    ends = [*mids, marks[-1]]
    return [e - s for s, e in zip(starts, ends)]


def summarize(checkpoints: Sequence[Checkpoint], duration_s: float) -> RouteSummary:
    by_level = {level: 0.0 for level in RiskLevel}
    for c in checkpoints:
        by_level[c.risk.level] += c.segment_miles
    total = sum(by_level.values())
    weighted = sum(int(level) * miles for level, miles in by_level.items())
    return RouteSummary(
        total_miles=total,
        duration_s=duration_s,
        miles_by_level=by_level,
        avg_risk=weighted / total if total else 0.0,
        worst=max((c.risk.level for c in checkpoints), default=RiskLevel.LOW),
    )


def ranking_key(s: RouteSummary, bucket_miles: float) -> tuple:
    """Lower is better. Mile counts are bucketed so tiny differences yield to travel time."""
    def bucket(level: RiskLevel) -> int:
        return int(s.miles_by_level[level] // bucket_miles)

    return (
        bucket(RiskLevel.NO_TRAVEL),
        bucket(RiskLevel.SEVERE),
        bucket(RiskLevel.HIGH),
        round(s.avg_risk, 1),
        s.duration_s,
    )


def rank(summaries: Mapping[str, RouteSummary], bucket_miles: float) -> list[str]:
    """Route ids, best first."""
    return sorted(summaries, key=lambda rid: ranking_key(summaries[rid], bucket_miles))


def explain(best_id: str, summaries: Mapping[str, RouteSummary]) -> str:
    best = summaries[best_id]
    if len(summaries) == 1:
        return "Only one route was available."
    if all(s.miles_by_level[RiskLevel.NO_TRAVEL] > 0 for s in summaries.values()):
        return "All routes cross No Travel conditions — consider delaying departure."

    fastest_id = min(summaries, key=lambda rid: summaries[rid].duration_s)
    fastest = summaries[fastest_id]
    if best_id == fastest_id:
        if best.miles_by_level[RiskLevel.SEVERE] + best.miles_by_level[RiskLevel.HIGH] == 0:
            return "Fastest route and clear of Severe or High weather."
        return "Fastest route, and no other route has less weather risk."

    extra_min = round((best.duration_s - fastest.duration_s) / 60)
    for level, name in ((RiskLevel.NO_TRAVEL, "No Travel"), (RiskLevel.SEVERE, "Severe"), (RiskLevel.HIGH, "High")):
        avoided = fastest.miles_by_level[level] - best.miles_by_level[level]
        if avoided >= 1:
            return f"Avoids {avoided:.0f} mi of {name} weather; {extra_min} min longer than the fastest route."
    return f"Lowest overall weather risk; {extra_min} min longer than the fastest route."


def safest_id(summaries: Mapping[str, RouteSummary], bucket_miles: float) -> str:
    """Lowest weather risk by the ranking rules, ignoring travel time."""
    return min(summaries, key=lambda rid: ranking_key(summaries[rid], bucket_miles)[:-1])
