"""One timed practice round: scoring keystrokes and summing them up."""

from __future__ import annotations

import random
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from typefaster.core.adaptive.content import (
    TARGET_INTERVAL_MS,
    Progress,
    is_mastered,
    is_slow,
)
from typefaster.core.adaptive.generator import Prompt, next_prompt
from typefaster.core.adaptive.stats import MIN_SAMPLES, KeyStats
from typefaster.core.layout import (
    ZHUYIN_MAPPING,
    KeyGuide,
    build_key_guide,
    key_id_for_text,
)

ROUND_SECONDS = 60.0
HARD_STOP_SECONDS = 75.0

_ZHUYIN_SYMBOLS = frozenset(ZHUYIN_MAPPING.values())
_WEAKEST = 3
_WEAKEST_MIN_SAMPLES = 5
# How many recently shown corpus lines are kept from coming straight back.
_RECENT = 120


@dataclass(frozen=True)
class Keystroke:
    target: str
    typed: str
    correct: bool
    wrong_shift: bool
    typed_key_id: str | None
    round_done: bool


@dataclass(frozen=True)
class RoundSummary:
    content_id: str
    seconds: float
    speed: float
    speed_unit: str
    accuracy: float
    correct: int
    total: int
    weakest: tuple[str, ...]
    unlocked: tuple[str, ...]
    slow: tuple[str, ...] = ()
    learning: tuple[str, ...] = ()
    target_ms: float = TARGET_INTERVAL_MS
    leveled_up: bool = False
    placement: bool = False


class AdaptiveSession:
    """Runs rounds of one content against a player's statistics and progress.

    Time is always passed in as seconds from any monotonic clock. ``today``
    returns a number that grows by one each calendar day (or ``None``); it
    is what lets keys come up for review after days away.
    """

    round_seconds = ROUND_SECONDS
    hard_stop_seconds = HARD_STOP_SECONDS

    def __init__(
        self,
        content_id: str,
        stats: KeyStats,
        progress: Progress,
        rng: random.Random | None = None,
        today: Callable[[], int | None] | None = None,
    ) -> None:
        self.content_id = content_id
        self.stats = stats
        self.progress = progress
        self.rng = rng or random.Random()
        self._today = today or (lambda: None)
        self._recent: deque[tuple[str, ...]] = deque(maxlen=_RECENT)
        self.summary: RoundSummary | None = None
        self._following: Prompt | None = None
        self.prompt = self._generate()
        self.position = 0
        self._reset_round()

    # -- what to type -----------------------------------------------------

    @property
    def current_target(self) -> str:
        return self.prompt.targets[self.position]

    @property
    def current_guide(self) -> KeyGuide:
        return build_key_guide(self.current_target)

    def upcoming(self, count: int) -> tuple[str, ...]:
        ahead = self.prompt.targets[self.position : self.position + count]
        if len(ahead) < count:
            if self._following is None:
                self._following = self._generate()
            ahead += self._following.targets[: count - len(ahead)]
        return ahead

    # -- the clock --------------------------------------------------------

    def remaining(self, now: float) -> float:
        return max(0.0, self.round_seconds - self._elapsed(now))

    def live(self, now: float) -> tuple[float, float]:
        """Speed and accuracy so far, by the same formulas as the summary."""

        seconds = self._elapsed(now)
        if seconds <= 0 or not self._total:
            return 0.0, 0.0
        return self._speed(seconds), self._correct / self._total

    def pause(self, now: float) -> None:
        if self._started is not None and self._paused_at is None:
            self._paused_at = now

    def resume(self, now: float) -> None:
        if self._paused_at is not None:
            self._paused_total += now - self._paused_at
            self._paused_at = None
        self._last_correct = None
        self._previous = None

    def expire(self, now: float) -> RoundSummary | None:
        if self.summary is not None or self._started is None:
            return None
        if self._elapsed(now) < self.hard_stop_seconds:
            return None
        return self._finish(now)

    def next_round(self) -> None:
        self.summary = None
        self._following = None
        self.prompt = self._generate()
        self.position = 0
        self._reset_round()

    # -- typing -----------------------------------------------------------

    def submit(
        self, typed: str, held_shift: str | None, now: float
    ) -> Keystroke | None:
        if self.summary is not None or len(typed) != 1:
            return None
        if self._started is None:
            self._started = now
        if self._paused_at is not None:
            self.resume(now)

        target = self.current_target
        guide = self.current_guide
        matches = self._matches(target, typed)
        wrong_shift = bool(
            matches
            and held_shift
            and guide.shift_key_id
            and held_shift != guide.shift_key_id
        )
        correct = matches and not wrong_shift

        if not self._attempted:
            # Only the first press at each position is scored.
            self._attempted = True
            self._total += 1
            interval = None
            if correct:
                self._correct += 1
                if self._last_correct is not None:
                    interval = (now - self._last_correct) * 1000.0
            self.stats.record(target, correct, interval, self._today(), self._previous)
            self._scored(target, correct, interval)

        round_done = False
        if correct:
            self._last_correct = now
            self._previous = target
            self._attempted = False
            self.position += 1
            group_done = any(
                group.start + group.length == self.position
                for group in self.prompt.groups
            )
            prompt_done = self.position >= len(self.prompt.targets)
            if prompt_done:
                group_done = True
                self.prompt = self._following or self._generate()
                self._following = None
                self.position = 0
            if group_done and self._is_over(now, prompt_done):
                self._finish(now)
                round_done = True

        return Keystroke(
            target=target,
            typed=typed,
            correct=correct,
            wrong_shift=wrong_shift,
            typed_key_id=key_id_for_text(typed),
            round_done=round_done,
        )

    # -- internals --------------------------------------------------------

    def _scored(self, target: str, correct: bool, interval: float | None) -> None:
        """Called for every scored press; for subclasses."""

    def _is_over(self, now: float, prompt_done: bool) -> bool:
        """Whether the round ends here, at the end of a word."""

        del prompt_done
        return self._elapsed(now) >= self.round_seconds

    def _tracked(self) -> tuple[str, ...]:
        """The keys the summary may comment on."""

        return self.progress.unlocked()

    def _generate(self) -> Prompt:
        prompt = next_prompt(
            self.content_id,
            self.progress.unlocked(),
            self.stats,
            self.rng,
            day=self._today(),
            recent=tuple(self._recent),
            target_ms=self.progress.target_ms,
        )
        self._recent.extend(prompt.sources)
        return prompt

    def _reset_round(self) -> None:
        self._started: float | None = None
        self._paused_at: float | None = None
        self._paused_total = 0.0
        self._last_correct: float | None = None
        self._previous: str | None = None
        self._attempted = False
        self._correct = 0
        self._total = 0

    def _elapsed(self, now: float) -> float:
        if self._started is None:
            return 0.0
        end = self._paused_at if self._paused_at is not None else now
        return max(0.0, end - self._started - self._paused_total)

    @staticmethod
    def _matches(target: str, typed: str) -> bool:
        if target in _ZHUYIN_SYMBOLS:
            return ZHUYIN_MAPPING.get(typed.lower()) == target
        return typed == target

    def _finish(self, now: float) -> RoundSummary:
        seconds = self._elapsed(now)
        zhuyin = self.content_id == "zhuyin"
        target_ms = self.progress.target_ms
        newly = self.progress.try_unlock(self.stats)
        leveled_up = not newly and self.progress.try_level_up(self.stats)
        weakest = self._weakest(exclude=newly)
        self.summary = RoundSummary(
            content_id=self.content_id,
            seconds=seconds,
            speed=self._speed(seconds),
            speed_unit="kpm" if zhuyin else "wpm",
            accuracy=self._correct / self._total if self._total else 0.0,
            correct=self._correct,
            total=self._total,
            weakest=weakest,
            slow=tuple(s for s in weakest if is_slow(s, self.stats, target_ms)),
            learning=tuple(
                s for s in self._tracked()
                if not newly
                and self.stats.samples(s) < MIN_SAMPLES
                and not is_mastered(s, self.stats)
            )[:_WEAKEST],
            unlocked=(newly,) if newly else (),
            target_ms=self.progress.target_ms if leveled_up else target_ms,
            leveled_up=leveled_up,
        )
        return self.summary

    def _speed(self, seconds: float) -> float:
        per_minute = self._correct / (seconds / 60.0) if seconds > 0 else 0.0
        return per_minute if self.content_id == "zhuyin" else per_minute / 5.0

    def _weakest(self, exclude: str | None) -> tuple[str, ...]:
        target_ms = self.progress.target_ms
        candidates = [
            sid
            for sid in self._tracked()
            if sid != exclude
            and self.stats.samples(sid) >= _WEAKEST_MIN_SAMPLES
            and (self.stats.accuracy(sid) < 1.0 or is_slow(sid, self.stats, target_ms))
        ]
        candidates.sort(
            key=lambda sid: (
                is_mastered(sid, self.stats, target_ms),
                self.stats.accuracy(sid),
                -(gap if (gap := self.stats.interval_ms(sid)) is not None else float("inf")),
            )
        )
        return tuple(candidates[:_WEAKEST])
