"""Rolling per-key practice statistics."""

from __future__ import annotations

import math
from collections import deque
from statistics import median

WINDOW = 30
MIN_SAMPLES = 20
MAX_INTERVAL_MS = 2000.0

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
    """The last ``WINDOW`` first attempts at each key."""

    def __init__(self) -> None:
        self._samples: dict[str, deque[_Sample]] = {}

    def record(self, target: str, correct: bool, interval_ms: float | None) -> None:
        if not correct or interval_ms is None or interval_ms > MAX_INTERVAL_MS:
            interval_ms = None
        window = self._samples.setdefault(stat_id(target), deque(maxlen=WINDOW))
        window.append((bool(correct), interval_ms))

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
        return {
            sid: [[correct, gap] for correct, gap in window]
            for sid, window in self._samples.items()
        }

    @classmethod
    def from_dict(cls, data: dict) -> KeyStats:
        stats = cls()
        if not isinstance(data, dict):
            return stats
        for sid, rows in data.items():
            if not isinstance(sid, str) or not isinstance(rows, list):
                continue
            window: deque[_Sample] = deque(maxlen=WINDOW)
            for row in rows:
                if not isinstance(row, list) or len(row) != 2:
                    continue
                correct, gap = row
                if not isinstance(correct, bool):
                    continue
                if isinstance(gap, bool) or not isinstance(gap, (int, float)) or not (math.isfinite(gap) and 0 <= gap <= MAX_INTERVAL_MS):
                    gap = None
                window.append((correct, None if gap is None else float(gap)))
            if window:
                stats._samples[sid] = window
        return stats
