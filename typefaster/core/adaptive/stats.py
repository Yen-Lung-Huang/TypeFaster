"""Rolling per-key practice statistics."""

from __future__ import annotations

import math
from collections import deque
from statistics import median

WINDOW = 30
MIN_SAMPLES = 20
MAX_INTERVAL_MS = 2000.0
IDLE_MS = 5000.0

# Spaced review: a key that is typed correctly once its interval has passed
# may wait twice as long before it is due again; a slip halves the wait.
MAX_STABILITY_DAYS = 60.0
# Transitions between two keys are kept as running averages.
PAIR_SPAN = 8
PAIR_MIN_SAMPLES = 4
_REVIEW_KEY = "_review"
_PAIRS_KEY = "_pairs"
_PLACED_KEY = "_placed"

_Sample = tuple[bool, float | None]


def stat_id(target: str) -> str:
    """The statistics bucket a typed character belongs to.

    Capital letters share one bucket: what is being learned is the Shift
    reach, not twenty-six separate keys.
    """

    if len(target) == 1 and target.isascii() and target.isupper():
        return "UPPER"
    return target


class KeyStats:
    """The last ``WINDOW`` first attempts at each key.

    Also remembers when each key was last tested (for review across
    days) and how well each transition from one key to the next goes.
    """

    def __init__(self) -> None:
        self._samples: dict[str, deque[_Sample]] = {}
        # sid -> [day last tested, days until it is due again]
        self._review: dict[str, list[float]] = {}
        # (previous sid, sid) -> [attempts, accuracy, mean gap in ms or None]
        self._pairs: dict[tuple[str, str], list] = {}
        # Keys shown to be known in a placement test, before there are enough
        # samples to tell.
        self.placed: set[str] = set()
        self._typical_pair: float | None = None
        self._typical_pair_known = False

    def record(
        self,
        target: str,
        correct: bool,
        interval_ms: float | None,
        day: int | None = None,
        previous: str | None = None,
    ) -> None:
        """Score one first attempt.

        ``day`` is any day number that grows by one per calendar day;
        ``previous`` is the key pressed just before this one, if the two were
        typed in one go.
        """

        if not correct or interval_ms is None or not 0 <= interval_ms < IDLE_MS:
            interval_ms = None
        else:
            interval_ms = min(interval_ms, MAX_INTERVAL_MS)
        sid = stat_id(target)
        window = self._samples.setdefault(sid, deque(maxlen=WINDOW))
        window.append((bool(correct), interval_ms))
        if day is not None:
            self._reviewed(sid, bool(correct), day)
        if previous is not None:
            self._paired(stat_id(previous), sid, bool(correct), interval_ms)

    def _reviewed(self, sid: str, correct: bool, day: int) -> None:
        entry = self._review.get(sid)
        if entry is None or day < entry[0]:
            self._review[sid] = [day, 1.0]
            return
        last, stability = entry
        # Early practice must not keep postponing the next test.
        if day - last < stability:
            return
        stability = stability * 2.0 if correct else stability / 2.0
        entry[0] = day
        entry[1] = min(MAX_STABILITY_DAYS, max(1.0, stability))

    def _paired(
        self, previous: str, sid: str, correct: bool, interval_ms: float | None
    ) -> None:
        entry = self._pairs.setdefault((previous, sid), [0, 0.0, None])
        self._typical_pair_known = False
        entry[0] = min(entry[0] + 1, 10**6)
        rate = 1.0 / min(entry[0], PAIR_SPAN)
        entry[1] += (float(correct) - entry[1]) * rate
        if interval_ms is not None:
            entry[2] = (
                interval_ms
                if entry[2] is None
                else entry[2] + (interval_ms - entry[2]) * rate
            )

    def due(self, sid: str, day: int | None) -> float:
        """0 when a key was just tested, rising to 1 when review is due."""

        entry = self._review.get(sid)
        if day is None or entry is None or day <= entry[0]:
            return 0.0
        return min(1.0, (day - entry[0]) / entry[1])

    def pair_need(self, previous: str, sid: str) -> float:
        """Extra practice a transition deserves: 0 (fine) and upwards."""

        entry = self._pairs.get((previous, sid))
        if entry is None or entry[0] < PAIR_MIN_SAMPLES:
            return 0.0
        need = 4.0 * (1.0 - entry[1])
        typical = self._typical_pair_ms()
        if entry[2] is not None and typical:
            need += 2.0 * min(1.0, max(0.0, entry[2] / typical - 1.0))
        return need

    def _typical_pair_ms(self) -> float | None:
        if not self._typical_pair_known:
            gaps = [e[2] for e in self._pairs.values() if e[2] is not None]
            self._typical_pair = median(gaps) if gaps else None
            self._typical_pair_known = True
        return self._typical_pair

    def sids(self) -> tuple[str, ...]:
        """Every key practised so far."""

        return tuple(self._samples)

    def samples(self, sid: str) -> int:
        return len(self._samples.get(sid, ()))

    def accuracy(self, sid: str) -> float:
        window = self._samples.get(sid)
        if not window:
            return 0.0
        return sum(correct for correct, _ in window) / len(window)

    def interval_ms(self, sid: str) -> float | None:
        timed = [gap for _, gap in self._samples.get(sid, ()) if gap is not None]
        if not timed:
            return None
        return sum(timed) / len(timed)

    def median_interval_ms(self) -> float | None:
        means = [self.interval_ms(sid) for sid in self._samples]
        known = [value for value in means if value is not None]
        return median(known) if known else None

    def to_dict(self) -> dict:
        data: dict = {
            sid: [[correct, gap] for correct, gap in window]
            for sid, window in self._samples.items()
        }
        if self._review:
            data[_REVIEW_KEY] = {
                sid: list(entry) for sid, entry in self._review.items()
            }
        if self._pairs:
            data[_PAIRS_KEY] = [
                [previous, sid, *entry]
                for (previous, sid), entry in self._pairs.items()
            ]
        if self.placed:
            data[_PLACED_KEY] = sorted(self.placed)
        return data

    @classmethod
    def from_dict(cls, data: dict) -> KeyStats:
        stats = cls()
        if not isinstance(data, dict):
            return stats
        stats._load_review(data.get(_REVIEW_KEY))
        stats._load_pairs(data.get(_PAIRS_KEY))
        placed = data.get(_PLACED_KEY)
        if isinstance(placed, list):
            stats.placed = {sid for sid in placed if isinstance(sid, str)}
        for sid, rows in data.items():
            if sid in (_REVIEW_KEY, _PAIRS_KEY, _PLACED_KEY):
                continue
            if not isinstance(sid, str) or not isinstance(rows, list):
                continue
            window: deque[_Sample] = deque(maxlen=WINDOW)
            for row in rows:
                if not isinstance(row, list) or len(row) != 2:
                    continue
                correct, gap = row
                if not isinstance(correct, bool):
                    continue
                window.append((correct, _gap(gap)))
            if window:
                stats._samples[sid] = window
        return stats

    def _load_review(self, data: object) -> None:
        if not isinstance(data, dict):
            return
        for sid, entry in data.items():
            if not isinstance(sid, str) or not isinstance(entry, list):
                continue
            if len(entry) != 2 or not all(_number(value) for value in entry):
                continue
            day, stability = entry
            self._review[sid] = [
                int(day),
                min(MAX_STABILITY_DAYS, max(1.0, float(stability))),
            ]

    def _load_pairs(self, data: object) -> None:
        if not isinstance(data, list):
            return
        for row in data:
            if not isinstance(row, list) or len(row) != 5:
                continue
            previous, sid, count, accuracy, gap = row
            if not isinstance(previous, str) or not isinstance(sid, str):
                continue
            if not _number(count) or not _number(accuracy) or count < 1:
                continue
            self._pairs[(previous, sid)] = [
                int(count),
                min(1.0, max(0.0, float(accuracy))),
                _gap(gap),
            ]


def _number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _gap(value: object) -> float | None:
    if not _number(value) or not 0 <= value <= MAX_INTERVAL_MS:
        return None
    return float(value)
