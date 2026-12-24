from __future__ import annotations

import random

import pytest

from typefaster.core.adaptive import CONTENTS, KeyStats, PlacementSession, Progress
from typefaster.core.adaptive.content import (
    LEVEL_SHARE,
    TARGET_INTERVAL_MS,
    TARGET_LEVELS_MS,
    is_mastered,
)
from typefaster.core.adaptive.session import AdaptiveSession
from typefaster.core.adaptive.store import load_profile, save_profile
from typefaster.core.layout import ZHUYIN_MAPPING

_KEYS = {symbol: key for key, symbol in ZHUYIN_MAPPING.items()}


def _run(content, gap, wrong=(), unlocked=0, seed=2):
    """Type a whole test at a steady pace, slipping on every key in ``wrong``."""

    stats, progress = KeyStats(), Progress(content, unlocked)
    session = PlacementSession(content, stats, progress, random.Random(seed))
    now = 0.0
    while session.summary is None:
        now += gap
        target = session.current_target
        shift = session.current_guide.shift_key_id
        if target in wrong:
            session.submit("~" if target != "~" else "a", None, now)
        session.submit(_KEYS.get(target, target), shift, now)
    return session.summary, stats, progress


@pytest.mark.parametrize("content", CONTENTS)
def test_a_fluent_typist_opens_everything_within_two_minutes(content) -> None:
    for seed in range(4):
        summary, stats, progress = _run(content, 0.3, seed=seed)
        assert progress.complete and summary.seconds < 120
        assert summary.placement and len(summary.unlocked) == len(progress.content.order)
        assert all(is_mastered(sid, stats) for sid in progress.unlocked())


@pytest.mark.parametrize("content", CONTENTS)
def test_a_beginner_opens_nothing_and_keeps_earlier_keys(content) -> None:
    summary, stats, progress = _run(content, 0.9, unlocked=3)
    assert progress.unlocked_count == 3 and summary.unlocked == ()
    assert not stats.placed


def test_one_unknown_key_is_opened_but_still_needs_practice() -> None:
    _, stats, progress = _run("english", 0.3, wrong=("q",))
    assert progress.complete
    assert not is_mastered("q", stats) and is_mastered("e", stats)


def test_unknown_symbols_stop_the_opening_before_them() -> None:
    order = Progress("english").content.order
    _, _, progress = _run("english", 0.3, wrong=tuple(order[24:]))
    assert 20 <= progress.unlocked_count <= 30


def test_placement_only_vouches_until_there_are_enough_samples() -> None:
    stats = KeyStats()
    stats.placed.add("a")
    assert is_mastered("a", stats) and not is_mastered("a", stats, 300.0)
    for _ in range(20):
        stats.record("a", False, None)
    assert not is_mastered("a", stats)


def _fluent(progress: Progress, gap: float, skip: int = 0) -> KeyStats:
    stats = KeyStats()
    for sid in progress.unlocked()[skip:]:
        for _ in range(30):
            stats.record("A" if sid == "UPPER" else sid, True, gap)
    return stats


def test_pace_rises_only_after_every_key_is_open() -> None:
    partial = Progress("english", 5)
    assert not partial.try_level_up(_fluent(partial, 100.0))
    progress = Progress("english", 999)
    assert progress.target_ms == TARGET_INTERVAL_MS
    assert progress.try_level_up(_fluent(progress, 500.0))
    assert progress.target_ms == TARGET_LEVELS_MS[1]
    assert not progress.try_level_up(_fluent(progress, 500.0))


def test_a_few_rare_keys_do_not_hold_the_pace_back() -> None:
    progress = Progress("english", 999)
    spare = int(len(progress.unlocked()) * (1 - LEVEL_SHARE))
    assert not Progress("english", 999).try_level_up(
        _fluent(progress, 200.0, skip=spare + 1)
    )
    assert progress.try_level_up(_fluent(progress, 200.0, skip=spare))


def test_the_last_level_is_the_end() -> None:
    progress = Progress("english", 999, level=999)
    assert progress.target_ms == TARGET_LEVELS_MS[-1]
    assert not progress.try_level_up(_fluent(progress, 50.0))


def test_a_round_announces_the_new_pace() -> None:
    progress = Progress("english", 999)
    session = AdaptiveSession(
        "english", _fluent(progress, 450.0), progress, random.Random(1)
    )
    session.submit(session.current_target, None, 0.0)
    summary = session.expire(100.0)
    assert summary.leveled_up and summary.target_ms == 400.0


def test_level_and_placed_keys_are_saved(tmp_path) -> None:
    path = tmp_path / "p.json"
    profile = load_profile(path)
    profile.progress["code"] = Progress("code", 999, level=2)
    profile.stats["code"].placed.add("a")
    profile.shortcuts.record("Ctrl+F", True, 400.0)
    profile.custom_text = "hello"
    save_profile(path, profile)
    again = load_profile(path)
    assert again.progress["code"].level == 2 and again.stats["code"].placed == {"a"}
    assert again.shortcuts.samples("Ctrl+F") == 1 and again.custom_text == "hello"
    assert again.progress["english"].level == 0
