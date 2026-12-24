from __future__ import annotations

from datetime import date

from typefaster.core.adaptive import KeyStats, Progress, build_report

TODAY = date(2026, 12, 25).toordinal()


def _round(when: str, speed: float = 30.0, **extra) -> dict:
    return {"when": when, "speed": speed, "seconds": 60.0, "accuracy": 0.9, **extra}


def test_an_empty_profile_has_an_empty_report() -> None:
    report = build_report([], KeyStats(), Progress("english"), TODAY)
    assert (report.rounds, report.best, report.recent, report.streak) == (0, 0, 0, 0)
    assert report.opened == 8 and report.total == len(report.keys)


def test_figures_and_streak() -> None:
    rounds = [
        _round("2026-12-20T09:00:00", 90.0),
        _round("2026-12-23T09:00:00", 20.0),
        _round("2026-12-24T09:00:00+08:00", 40.0),
        _round("nonsense", 30.0, seconds=None, accuracy=None),
    ]
    report = build_report(rounds, KeyStats(), Progress("english"), TODAY)
    assert report.streak == 2  # yesterday still counts before today's practice
    assert report.best == 90.0 and report.recent == 45.0 and report.minutes == 3.0
    later = build_report(rounds, KeyStats(), Progress("english"), TODAY + 2)
    assert later.streak == 0


def test_key_states_and_reviews() -> None:
    stats = KeyStats()
    for _ in range(20):
        stats.record("a", True, 200.0, day=TODAY - 1)
        stats.record("s", True, 200.0, day=TODAY)
    report = build_report([], stats, Progress("english"), TODAY)
    states = dict(report.keys)
    assert states["a"] == "mastered" and states["d"] == "learning"
    assert states["e"] == "locked" and report.due == ("a",)


def test_content_without_unlocking_lists_what_was_practised() -> None:
    stats = KeyStats()
    stats.record("Ctrl+F", True, 200.0)
    report = build_report([], stats, None, TODAY)
    assert report.keys == (("Ctrl+F", "learning"),) and report.total == 1
