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


def test_a_key_becomes_due_as_days_pass_and_waits_longer_once_recalled() -> None:
    stats = KeyStats()
    stats.record("a", True, 200.0, day=100)
    assert stats.due("a", 100) == 0.0
    assert stats.due("a", 101) == 1.0  # first interval is one day

    stats.record("a", True, 200.0, day=101)  # recalled: interval doubles
    assert stats.due("a", 102) == 0.5
    assert stats.due("a", 103) == 1.0

    stats.record("a", False, None, day=103)  # forgotten: interval halves
    assert stats.due("a", 104) == 1.0
    assert stats.due("never typed", 104) == 0.0
    assert stats.due("a", None) == 0.0


def test_practising_early_does_not_stretch_the_review_interval() -> None:
    stats = KeyStats()
    stats.record("a", True, 200.0, day=10)
    stats.record("a", True, 200.0, day=11)  # interval is now two days
    stats.record("a", True, 200.0, day=12)  # only one day later: not a test
    assert stats.due("a", 14) == 1.0
    assert stats.due("a", 13) == 1.0


def test_a_clumsy_transition_needs_practice_once_seen_enough() -> None:
    stats = KeyStats()
    for _ in range(3):
        stats.record("b", False, None, previous="a")
    assert stats.pair_need("a", "b") == 0.0  # too few attempts to judge
    stats.record("b", False, None, previous="a")
    for _ in range(8):
        stats.record("d", True, 200.0, previous="s")
    assert stats.pair_need("a", "b") > 3.0
    assert stats.pair_need("s", "d") == 0.0
    assert stats.pair_need("x", "y") == 0.0


def test_a_slow_transition_needs_practice() -> None:
    stats = KeyStats()
    for previous, target, gap in (
        ("a", "s", 150.0),
        ("s", "d", 160.0),
        ("q", "z", 900.0),
    ):
        for _ in range(6):
            stats.record(target, True, gap, previous=previous)
    assert stats.pair_need("q", "z") > stats.pair_need("a", "s") == 0.0


def test_review_and_transitions_round_trip_and_ignore_rubbish() -> None:
    stats = KeyStats()
    for day in (5, 6):
        stats.record("a", True, 180.0, day=day, previous="s")
    for _ in range(5):
        stats.record("b", False, None, day=6, previous="a")
    data = stats.to_dict()
    restored = KeyStats.from_dict(data)
    assert restored.due("a", 7) == stats.due("a", 7) == 0.5
    assert restored.pair_need("a", "b") == stats.pair_need("a", "b") > 0
    assert restored.samples("a") == 2

    data["_review"] = {"a": [float("nan"), 2], "b": "soon", "c": [3, -5]}
    data["_pairs"] = [["a", "b", 0, 1.0, 10], ["a"], "x", ["a", "c", 6, 7.0, -1]]
    odd = KeyStats.from_dict(data)
    assert odd.due("a", 99) == 0.0 and odd.due("c", 4) == 1.0
    assert odd.pair_need("a", "b") == 0.0 and odd.pair_need("a", "c") == 0.0


def test_daily_practice_keeps_the_schedule_and_caps_the_wait() -> None:
    stats = KeyStats()
    for day in range(64):
        stats.record("a", True, 200, day=day)
        stats.record("a", False, None, day=day)
    assert stats.due("a", 122) < 1
    assert stats.due("a", 123) == 1
    stats.record("a", True, 200, day=10)
    stats.record("a", False, None, day=11)
    assert stats.due("a", 12) == 1


def test_bad_numbers_and_long_hesitations() -> None:
    huge = 10**400
    stats = KeyStats.from_dict(
        {
            "_review": {"a": [huge, 2]},
            "_pairs": [["b", "a", huge, 1, 200]],
            "a": [[True, huge]],
        }
    )
    assert stats.interval_ms("a") is None
    assert stats.due("a", 2) == 0
    stats.record("a", True, 2500)
    stats.record("a", True, 5000)
    assert stats.interval_ms("a") == 2000


def test_transition_recovers_and_typical_speed_is_refreshed() -> None:
    stats = KeyStats()
    for _ in range(8):
        stats.record("b", False, None, previous="a")
    for _ in range(30):
        stats.record("b", True, 800, previous="a")
    assert stats.pair_need("a", "b") < 0.2
    for key in "cd":
        stats.record(key, True, 200, previous="a")
    assert stats.pair_need("a", "b") > 1
