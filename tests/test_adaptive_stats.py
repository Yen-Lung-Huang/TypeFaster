from __future__ import annotations

from typefaster.core.adaptive.stats import WINDOW, KeyStats, stat_id


def test_uppercase_letters_share_one_bucket() -> None:
    assert stat_id("A") == stat_id("Z") == "UPPER"
    assert stat_id("a") == "a" and stat_id("?") == "?" and stat_id("ㄇ") == "ㄇ"


def test_accuracy_uses_only_the_last_window() -> None:
    stats = KeyStats()
    for _ in range(WINDOW):
        stats.record("a", False, None)
    for _ in range(WINDOW):
        stats.record("a", True, 200.0)
    assert stats.samples("a") == WINDOW
    assert stats.accuracy("a") == 1.0


def test_unknown_key_has_no_data() -> None:
    stats = KeyStats()
    assert stats.samples("q") == 0
    assert stats.accuracy("q") == 0.0
    assert stats.interval_ms("q") is None
    assert stats.median_interval_ms() is None


def test_long_pauses_and_wrong_keys_do_not_count_as_reaction_time() -> None:
    stats = KeyStats()
    stats.record("a", True, 300.0)
    stats.record("a", True, 9000.0)  # walked away
    stats.record("a", False, 100.0)  # wrong key
    stats.record("a", True, None)  # first key of a round
    assert stats.interval_ms("a") == 300.0
    assert stats.samples("a") == 4


def test_round_trips_through_a_dict() -> None:
    stats = KeyStats()
    stats.record("A", True, 250.0)
    stats.record("ㄇ", False, None)
    again = KeyStats.from_dict(stats.to_dict())
    assert again.accuracy("UPPER") == 1.0
    assert again.interval_ms("UPPER") == 250.0
    assert again.samples("ㄇ") == 1
