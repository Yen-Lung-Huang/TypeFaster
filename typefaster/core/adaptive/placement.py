"""A short test that opens the keys a player already knows."""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Callable
from statistics import median

from typefaster.core.adaptive.content import TARGET_INTERVAL_MS, Progress
from typefaster.core.adaptive.corpus import Entry, Group
from typefaster.core.adaptive.generator import Prompt, entries_for, joined
from typefaster.core.adaptive.session import AdaptiveSession, RoundSummary
from typefaster.core.adaptive.stats import KeyStats, stat_id

PLACEMENT_SECONDS = 120.0
_FIRST_STAGE = 8  # keys from the unlock order tested along with the start keys
_STAGE = 9
_REPEATS = 3
_LINE_KEYS = 36
# New keys shown per key typed, below which a line of text is not worth it.
_MIN_YIELD = 0.3
# Share of the keys that must be known for the test to go on, and for a
# stretch of the unlock order to be opened.
PASS_SHARE = 0.8


class PlacementSession(AdaptiveSession):
    """Types through the unlock order until it gets too hard or time is up.

    Finishing sets ``progress`` and marks the known keys in ``stats``; a test
    that is abandoned leaves the unlocked keys as they were.
    """

    round_seconds = PLACEMENT_SECONDS
    hard_stop_seconds = PLACEMENT_SECONDS + 15.0

    def __init__(
        self,
        content_id: str,
        stats: KeyStats,
        progress: Progress,
        rng: random.Random | None = None,
        today: Callable[[], int | None] | None = None,
    ) -> None:
        rng = rng or random.Random()
        self._presses: dict[str, list[tuple[bool, float | None]]] = {}
        # Each line with the keys that must be known before the next one, or
        # nothing if the stage goes on.
        self._lines = _plan(content_id, progress, rng)
        self._served = 0
        self._typed = 0
        super().__init__(content_id, stats, progress, rng, today)

    def knows(self, sid: str) -> bool:
        """At most one slip, at a pace that would unlock the next key."""

        presses = self._presses.get(sid, ())
        gaps = [gap for _, gap in presses if gap is not None]
        # The median, because the first key of every line includes reading it.
        return (
            len(presses) >= 2
            and sum(not correct for correct, _ in presses) <= 1
            and bool(gaps)
            and median(gaps) <= TARGET_INTERVAL_MS
        )

    def _scored(self, target: str, correct: bool, interval: float | None) -> None:
        self._presses.setdefault(stat_id(target), []).append((correct, interval))

    def _generate(self) -> Prompt:
        index = min(self._served, len(self._lines) - 1)
        self._served += 1
        return self._lines[index][0]

    def _is_over(self, now: float, prompt_done: bool) -> bool:
        if super()._is_over(now, prompt_done):
            return True
        if not prompt_done:
            return False
        stage = self._lines[self._typed][1]
        self._typed += 1
        if self._typed >= len(self._lines):
            return True
        return bool(stage) and self._share(stage) < PASS_SHARE

    def _share(self, sids: tuple[str, ...]) -> float:
        return sum(self.knows(sid) for sid in sids) / len(sids)

    def _finish(self, now: float) -> RoundSummary:
        progress, before = self.progress, self.progress.unlocked()
        order, start = progress.content.order, progress.content.start
        opened = 0
        if self._share(start) >= PASS_SHARE:
            for count in range(1, len(order) + 1):
                if (
                    self.knows(order[count - 1])
                    and self._share(order[:count]) >= PASS_SHARE
                ):
                    opened = count
        progress.unlocked_count = max(progress.unlocked_count, opened)
        self.stats.placed.update(
            sid for sid in progress.unlocked() if self.knows(sid)
        )
        seconds = self._elapsed(now)
        self.summary = RoundSummary(
            content_id=self.content_id,
            seconds=seconds,
            speed=self._speed(seconds),
            speed_unit="kpm" if self.content_id == "zhuyin" else "wpm",
            accuracy=self._correct / self._total if self._total else 0.0,
            correct=self._correct,
            total=self._total,
            weakest=self._weakest(exclude=None),
            unlocked=tuple(s for s in progress.unlocked() if s not in before),
            placement=True,
        )
        return self.summary


def _plan(
    content_id: str, progress: Progress, rng: random.Random
) -> list[tuple[Prompt, tuple[str, ...]]]:
    content = progress.content
    lines: list[tuple[Prompt, tuple[str, ...]]] = []
    seen: Counter[str] = Counter()
    ends = [*range(_FIRST_STAGE, len(content.order), _STAGE), len(content.order)]
    tested = 0
    for end in ends:
        new = content.order[tested:end]
        if not tested:
            new = content.start + new
        tested = end
        allowed = content.start + content.order[:end]
        entries = _cover(new, entries_for(content_id, allowed), seen, rng)
        spaced = content_id != "zhuyin"
        stage: list[Prompt] = []
        line: list[Entry] = []
        for entry in entries:
            if line and sum(len(e.targets) for e in [*line, entry]) > _LINE_KEYS:
                stage.append(joined("placement", line, spaced))
                line = []
            line.append(entry)
        if line:
            stage.append(joined("placement", line, spaced))
        lines.extend((prompt, ()) for prompt in stage[:-1])
        lines.extend((prompt, new) for prompt in stage[-1:])
    return lines


def _cover(
    new: tuple[str, ...],
    pool: tuple[Entry, ...],
    seen: Counter[str],
    rng: random.Random,
) -> list[Entry]:
    """Few, short entries that together show every new key ``_REPEATS`` times."""

    shuffled = [entry for entry in pool if entry.kind != "passage"]
    rng.shuffle(shuffled)
    counts = [Counter(stat_id(t) for t in entry.targets) for entry in shuffled]
    chosen: list[Entry] = []
    while missing := {s: _REPEATS - seen[s] for s in new if seen[s] < _REPEATS}:
        best, best_value = None, 0.0
        for index, count in enumerate(counts):
            gain = sum(
                min(count[sid], need) for sid, need in missing.items() if sid in count
            )
            value = gain / (len(shuffled[index].targets) + 2)
            if value > best_value:
                best, best_value = index, value
        if best is None or best_value < _MIN_YIELD:
            # The texts show these keys too rarely: type them on their own.
            for text in _clusters(tuple(missing), rng):
                chosen.append(Entry("word", tuple(text), (Group(text, 0, len(text)),)))
                seen.update(stat_id(t) for t in text)
            continue
        chosen.append(shuffled.pop(best))
        seen.update(counts.pop(best))
    return chosen


def _clusters(sids: tuple[str, ...], rng: random.Random) -> list[str]:
    """The keys in groups of up to three, digits and letters apart from symbols."""

    keys = [rng.choice("ASDFJKL") if sid == "UPPER" else sid for sid in sids]
    rng.shuffle(keys)
    clusters: list[str] = []
    for kind in (True, False):
        same = [key for key in keys if key.isalnum() is kind]
        clusters += ["".join(same[i : i + 3]) for i in range(0, len(same), 3)]
    return clusters


__all__ = ["PLACEMENT_SECONDS", "PlacementSession"]
