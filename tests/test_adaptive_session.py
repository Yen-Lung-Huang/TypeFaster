from __future__ import annotations

import random

from typefaster.core.adaptive.content import Progress
from typefaster.core.adaptive.corpus import Group
from typefaster.core.adaptive.generator import Prompt
from typefaster.core.adaptive.session import (
    HARD_STOP_SECONDS,
    ROUND_SECONDS,
    AdaptiveSession,
)
from typefaster.core.adaptive.stats import KeyStats


def _session(text: str = "as df", content_id: str = "english") -> AdaptiveSession:
    session = AdaptiveSession(
        content_id, KeyStats(), Progress(content_id), random.Random(7)
    )
    targets = tuple(text)
    groups, start = [], 0
    for word in text.split(" "):
        length = len(word) + (1 if start + len(word) < len(targets) else 0)
        groups.append(Group(word, start, length))
        start += length
    session.prompt, session.position = Prompt("word", targets, tuple(groups)), 0
    return session


def test_clock_starts_on_the_first_key() -> None:
    session = _session()
    assert session.remaining(100.0) == ROUND_SECONDS
    session.submit("a", None, 100.0)
    assert session.remaining(110.0) == ROUND_SECONDS - 10.0


def test_wrong_key_stays_put_and_counts_once() -> None:
    session = _session()
    first = session.submit("x", None, 0.0)
    session.submit("y", None, 0.2)
    ok = session.submit("a", None, 0.4)
    assert (first.correct, first.target, first.typed_key_id) == (False, "a", "x")
    assert ok.correct and session.position == 1
    assert session.stats.samples("a") == 1 and session.stats.accuracy("a") == 0.0


def test_reaction_time_is_measured_between_correct_keys_only() -> None:
    session = _session()
    session.submit("a", None, 0.0)
    session.submit("s", None, 0.25)
    assert session.stats.interval_ms("a") is None
    assert session.stats.interval_ms("s") == 250.0


def test_same_hand_shift_is_wrong() -> None:
    session = _session("As")
    result = session.submit("A", "left_shift", 0.0)
    assert not result.correct and result.wrong_shift and session.position == 0
    assert session.submit("A", "right_shift", 0.3).correct


def test_non_single_characters_are_ignored() -> None:
    session = _session()
    for typed in ("", "ab", "Shift"):
        assert session.submit(typed, None, 0.0) is None
    assert session.position == 0 and session.remaining(50.0) == ROUND_SECONDS


def test_round_ends_at_the_first_word_boundary_after_sixty_seconds() -> None:
    session = _session("as df")
    session.submit("a", None, 0.0)
    assert not session.submit("s", None, 61.0).round_done  # mid-word
    done = session.submit(" ", None, 61.5)  # finishes the group "as"
    assert done.round_done and session.summary is not None
    assert session.submit("d", None, 62.0) is None
    assert session.summary.total == 3 and session.summary.correct == 3
    assert session.summary.speed_unit == "wpm"
    assert abs(session.summary.speed - 3 / 5 / (61.5 / 60)) < 1e-6


def test_abandoned_round_is_force_ended() -> None:
    session = _session()
    session.submit("a", None, 0.0)
    assert session.expire(HARD_STOP_SECONDS - 1) is None
    summary = session.expire(HARD_STOP_SECONDS + 1)
    assert summary is not None and summary is session.summary and summary.total == 1


def test_pause_does_not_consume_time_or_pollute_reaction_time() -> None:
    session = _session()
    session.submit("a", None, 0.0)
    session.pause(10.0)
    session.resume(500.0)
    assert session.remaining(500.0) == ROUND_SECONDS - 10.0
    session.submit("s", None, 500.3)
    assert session.stats.interval_ms("s") is None


def test_upcoming_looks_past_the_end_of_the_prompt() -> None:
    session = _session("as")
    ahead = session.upcoming(5)
    assert ahead[:2] == ("a", "s") and len(ahead) == 5
    session.submit("a", None, 0.0)
    session.submit("s", None, 0.2)
    assert session.prompt.targets[:3] == ahead[2:5]


def test_zhuyin_is_matched_by_key_and_scored_in_keys_per_minute() -> None:
    session = _session("ㄇㄠ", "zhuyin")
    assert session.submit("a", None, 0.0).correct  # 'a' key types ㄇ
    session.submit("l", None, 30.0)
    summary = session.expire(HARD_STOP_SECONDS + 1)
    assert summary.speed_unit == "kpm"


def test_next_round_resets_the_clock_but_keeps_the_stats() -> None:
    session = _session()
    session.submit("a", None, 0.0)
    session.expire(HARD_STOP_SECONDS + 1)
    session.next_round()
    assert session.summary is None and session.remaining(999.0) == ROUND_SECONDS
    assert session.stats.samples("a") == 1


def test_live_numbers_match_the_summary_formula() -> None:
    session = _session("as df")
    assert session.live(5.0) == (0.0, 0.0)
    session.submit("a", None, 0.0)
    session.submit("x", None, 1.0)
    session.submit("s", None, 2.0)
    speed, accuracy = session.live(30.0)
    assert abs(speed - 1 / 5 / (30.0 / 60)) < 1e-6
    assert accuracy == 0.5


def test_days_and_transitions_are_recorded_while_typing() -> None:
    days = iter([20, 20, 20, 20, 23, 23, 23, 23, 23, 23])
    session = AdaptiveSession(
        "english",
        KeyStats(),
        Progress("english"),
        random.Random(7),
        today=lambda: next(days),
    )
    session.prompt, session.position = (
        Prompt("word", tuple("asas"), (Group("asas", 0, 4),)),
        0,
    )
    for index, key in enumerate("as"):
        session.submit(key, None, index * 0.2)
    assert session.stats.due("a", 23) == 1.0
    for _ in range(3):
        session.stats.record("s", False, None, previous="a")
    assert session.stats.pair_need("a", "s") > 0  # the typed pair was counted too


def test_a_pause_breaks_the_transition() -> None:
    session = _session("asdf")
    session.submit("a", None, 0.0)
    session.pause(0.1)
    session.resume(5.0)
    session.submit("s", None, 5.1)
    for _ in range(3):
        session.stats.record("s", False, None, previous="a")
    assert session.stats.pair_need("a", "s") == 0.0  # only three attempts known


def test_the_same_line_is_not_served_twice_in_a_row() -> None:
    content = Progress("english", unlocked_count=99)
    stats = KeyStats()
    for sid in content.unlocked():
        for _ in range(20):
            stats.record(sid, True, 200)
    session = AdaptiveSession("english", stats, content, random.Random(3))
    seen: list[tuple[str, ...]] = list(session.prompt.sources)
    for _ in range(40):
        session.next_round()
        assert not set(session.prompt.sources) & set(seen[-20:])
        seen.extend(session.prompt.sources)


def test_a_slow_key_is_reported_among_the_weakest() -> None:
    session = _session("as df")
    for _ in range(25):
        session.stats.record("a", True, 900.0)
        session.stats.record("s", True, 150.0)
    assert session._weakest(exclude=None) == ("a",)


def test_slow_blocker_precedes_mastered_keys_with_one_slip() -> None:
    session = _session()
    for i in range(30):
        for sid in "sdf":
            session.stats.record(sid, i != 0, 150)
        session.stats.record("a", True, 800)
    summary = session._finish(60)
    assert summary.weakest[0] == "a"
    assert summary.slow == ("a",)
