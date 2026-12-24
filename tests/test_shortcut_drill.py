from __future__ import annotations

import random

from typefaster.core.adaptive import KeyStats
from typefaster.core.layout import keys_for_shortcut
from typefaster.core.programmer_training import (
    load_programmer_curriculum,
    normalize_shortcut,
)
from typefaster.core.shortcut_drill import RUN_LENGTH, ShortcutDrill

_ALL = load_programmer_curriculum().lesson("shortcuts").targets


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


def _drill(stats=None, seed=1, day=None):
    clock = Clock()
    drill = ShortcutDrill(
        stats or KeyStats(), clock, lambda: day, random.Random(seed)
    )
    return drill, clock


def _targets(drill) -> tuple[str, ...]:
    return drill.session._lesson.targets


def _met(count: int, correct: bool = True) -> KeyStats:
    stats = KeyStats()
    for target in _ALL[:count]:
        for _ in range(20):
            stats.record(target, correct, 500.0 if correct else None)
    return stats


def test_every_shortcut_is_canonical_and_on_the_keyboard() -> None:
    for target in _ALL:
        assert normalize_shortcut(target) == target
        assert keys_for_shortcut(target)


def test_the_first_run_teaches_the_basics_in_order() -> None:
    drill, _ = _drill()
    assert _targets(drill) == _ALL[:10]


def test_new_shortcuts_arrive_a_few_at_a_time_once_the_old_ones_stick() -> None:
    ready = set(_targets(_drill(_met(10))[0]))
    assert len(ready) == RUN_LENGTH and len(ready - set(_ALL[:10])) == 3
    struggling = set(_targets(_drill(_met(10, correct=False))[0]))
    assert struggling == set(_ALL[:10])


def test_weak_shortcuts_come_up_more_often() -> None:
    stats = _met(len(_ALL))
    for _ in range(30):
        stats.record("F9", False, None)
    seen = [t for seed in range(60) for t in _targets(_drill(stats, seed)[0])]
    assert seen.count("F9") > 1.3 * seen.count("F8")


def test_only_first_answers_are_scored_and_reaction_is_timed() -> None:
    drill, clock = _drill(day=5)
    session = drill.session
    session.attempt("Ctrl+F")
    clock.now = 1.0
    session.attempt("Ctrl+Q")  # wrong
    clock.now = 1.5
    session.attempt("Ctrl+P")
    clock.now = 2.2
    session.attempt("F12")
    assert drill.stats.samples("Ctrl+P") == 1
    assert drill.stats.accuracy("Ctrl+P") == 0.0
    assert drill.stats.due("Ctrl+F", 6) == 1.0
    assert drill.stats.interval_ms("Ctrl+F") is None


def test_time_away_is_not_reaction_time() -> None:
    drill, clock = _drill()
    drill.session.attempt("Ctrl+F")
    drill.pause()
    clock.now = 1.0
    drill.session.attempt("Ctrl+P")
    assert drill.stats.interval_ms("Ctrl+P") is None
