"""Adaptive runs of the editor-shortcut lesson."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import replace

from typefaster.core.adaptive.generator import key_weight
from typefaster.core.adaptive.stats import KeyStats
from typefaster.core.programmer_training import (
    ProgrammerTrainingSession,
    TrainingLesson,
)

RUN_LENGTH = 12
_FIRST_RUN = 10
_NEW_PER_RUN = 3
# New shortcuts wait until the ones already met are mostly right.
_READY = 0.8


class ShortcutDrill:
    """Chooses shortcuts by how well, how fast and how recently they went.

    ``stats`` is updated as the player answers.
    """

    def __init__(
        self,
        stats: KeyStats,
        clock: Callable[[], float],
        today: Callable[[], int | None] | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self.stats = stats
        self._clock = clock
        self._today = today or (lambda: None)
        self._rng = rng or random.Random()
        self._asked_at: float | None = None
        self.started_at: float | None = None
        self.session = ProgrammerTrainingSession(
            plan=self.plan, on_first_attempt=self._answered
        )

    def plan(self, lesson: TrainingLesson) -> TrainingLesson:
        self._asked_at = self.started_at = None
        met = [e for e in lesson.exercises if self.stats.samples(e.target)]
        unmet = [e for e in lesson.exercises if not self.stats.samples(e.target)]
        if not met:
            return replace(lesson, exercises=tuple(unmet[:_FIRST_RUN]))
        right = sum(self.stats.accuracy(e.target) for e in met) / len(met)
        new = unmet[:_NEW_PER_RUN] if right >= _READY else []
        day = self._today()
        # Weighted sampling without replacement.
        ranked = sorted(
            met,
            key=lambda e: (
                self._rng.random() ** (1.0 / key_weight(e.target, self.stats, day))
            ),
            reverse=True,
        )
        chosen = ranked[: RUN_LENGTH - len(new)] + new
        self._rng.shuffle(chosen)
        return replace(lesson, exercises=tuple(chosen))

    def pause(self) -> None:
        """Forget when the current shortcut was shown: the player was away."""

        self._asked_at = None

    def _answered(self, target: str, correct: bool) -> None:
        now = self._clock()
        if self.started_at is None:
            self.started_at = now
        interval = None if self._asked_at is None else (now - self._asked_at) * 1000.0
        self.stats.record(target, correct, interval, self._today())
        self._asked_at = now


__all__ = ["RUN_LENGTH", "ShortcutDrill"]
