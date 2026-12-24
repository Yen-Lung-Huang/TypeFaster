"""Long-term progress, worked out from a saved profile."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from typefaster.core.adaptive.content import (
    TARGET_INTERVAL_MS,
    Progress,
    is_mastered,
)
from typefaster.core.adaptive.stats import KeyStats

RECENT_ROUNDS = 10


@dataclass(frozen=True)
class ProgressReport:
    rounds: int
    minutes: float
    best: float
    recent: float  # average speed of the last ``RECENT_ROUNDS`` rounds
    accuracy: float  # average accuracy of the same rounds
    streak: int  # days in a row with practice, up to today or yesterday
    speeds: tuple[float, ...]
    opened: int
    total: int
    keys: tuple[tuple[str, str], ...]  # (key, "mastered"|"learning"|"locked")
    due: tuple[str, ...]  # keys whose review interval has passed
    target_ms: float


def build_report(
    rounds: Sequence[dict],
    stats: KeyStats,
    progress: Progress | None,
    today: int | None,
) -> ProgressReport:
    """``rounds`` are the saved rounds of one content, oldest first."""

    speeds = tuple(float(entry["speed"]) for entry in rounds)
    recent = list(rounds)[-RECENT_ROUNDS:]
    if progress is not None and progress.content.start:
        opened = progress.unlocked()
        everything = progress.content.start + progress.content.order
        target_ms = progress.target_ms
    else:
        opened = everything = tuple(sid for sid in stats.sids() if sid != " ")
        target_ms = TARGET_INTERVAL_MS
    usable = set(opened)
    keys = tuple(
        (
            sid,
            "locked"
            if sid not in usable
            else "mastered"
            if is_mastered(sid, stats, target_ms)
            else "learning",
        )
        for sid in everything
    )
    return ProgressReport(
        rounds=len(rounds),
        minutes=sum(_number(entry.get("seconds")) for entry in rounds) / 60.0,
        best=max(speeds, default=0.0),
        recent=_mean(float(entry["speed"]) for entry in recent),
        accuracy=_mean(_number(entry.get("accuracy")) for entry in recent),
        streak=_streak(rounds, today),
        speeds=speeds,
        opened=len(opened),
        total=len(everything),
        keys=keys,
        due=tuple(sid for sid in opened if stats.due(sid, today) >= 1.0),
        target_ms=target_ms,
    )


def _streak(rounds: Sequence[dict], today: int | None) -> int:
    if today is None:
        return 0
    days = set()
    for entry in rounds:
        try:
            days.add(date.fromisoformat(str(entry.get("when"))[:10]).toordinal())
        except ValueError:
            continue
    day = today if today in days else today - 1
    count = 0
    while day in days:
        count += 1
        day -= 1
    return count


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0.0
    return float(value) if 0 <= value < float("inf") else 0.0


def _mean(values) -> float:
    values = list(values)
    return sum(values) / len(values) if values else 0.0


__all__ = ["ProgressReport", "build_report"]
