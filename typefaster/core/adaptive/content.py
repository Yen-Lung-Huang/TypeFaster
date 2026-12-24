"""What each practice content starts with and unlocks, in order."""

from __future__ import annotations

from dataclasses import dataclass

from typefaster.core.adaptive.stats import MIN_SAMPLES, KeyStats

CONTENTS = ("english", "zhuyin", "code")
MASTERY = 0.95
# A key also has to be quick before the next one opens: on average no more
# than this long after the key before it (600 ms is about 20 words a minute).
TARGET_INTERVAL_MS = 600.0
# Once every key is open the pace to reach rises step by step
# (20, 30, 40, 50, 60 and 80 words a minute).
TARGET_LEVELS_MS = (TARGET_INTERVAL_MS, 400.0, 300.0, 240.0, 200.0, 150.0)
# Share of the keys that must keep the pace before it rises. Not all of them:
# a rare symbol should not hold everything else back.
LEVEL_SHARE = 0.9

_ENGLISH_START = tuple("asdfjkl;")
_ENGLISH_ORDER = (
    *"etoinrhucmpgywbvxqz",
    *",.'?",
    "UPPER",
    *"1234567890",
    *'!:"()-',
)

_ZHUYIN_START = tuple("ㄇㄋㄎㄑㄨㄜㄠㄤ")
# Estimated from how common each symbol is in everyday Mandarin, not taken
# from a frequency table.
_ZHUYIN_ORDER = tuple("ㄧˋˊㄉˇㄕㄢㄅㄓㄐㄥㄌㄒㄏㄛㄣㄍㄩㄟㄚㄗㄡ˙ㄞㄖㄊㄔㄈㄘㄙㄆㄝㄦ")

# Code cannot be written without letters, so they are available from the
# start and the symbols are what gets unlocked.
_CODE_START = (*"abcdefghijklmnopqrstuvwxyz", *"0123456789", ";")
_CODE_ORDER = (*"().,=_\"':{}[]/-+*<>!#&|\\%@$^~`?", "UPPER")


@dataclass(frozen=True)
class Content:
    id: str
    start: tuple[str, ...]
    order: tuple[str, ...]


_BY_ID = {
    "english": Content("english", _ENGLISH_START, _ENGLISH_ORDER),
    "zhuyin": Content("zhuyin", _ZHUYIN_START, _ZHUYIN_ORDER),
    "code": Content("code", _CODE_START, _CODE_ORDER),
    # The player's own text: nothing to unlock, so it is not in ``CONTENTS``.
    "custom": Content("custom", (), ()),
}


def get_content(content_id: str) -> Content:
    try:
        return _BY_ID[content_id]
    except KeyError:
        raise ValueError(f"unsupported content: {content_id!r}") from None


def is_mastered(
    sid: str, stats: KeyStats, target_ms: float = TARGET_INTERVAL_MS
) -> bool:
    if stats.samples(sid) < MIN_SAMPLES:
        # A placement test only vouches for the starting pace.
        return sid in stats.placed and target_ms >= TARGET_INTERVAL_MS
    return stats.accuracy(sid) >= MASTERY and not is_slow(sid, stats, target_ms)


def is_slow(sid: str, stats: KeyStats, target_ms: float = TARGET_INTERVAL_MS) -> bool:
    """Practised enough to judge, yet not reached quickly enough."""

    if stats.samples(sid) < MIN_SAMPLES:
        return False
    interval = stats.interval_ms(sid)
    return interval is None or interval > target_ms


class Progress:
    """How far one content's unlock order has been opened up."""

    def __init__(
        self, content_id: str, unlocked_count: int = 0, level: int = 0
    ) -> None:
        self.content = get_content(content_id)
        self.content_id = content_id
        self.unlocked_count = max(0, min(int(unlocked_count), len(self.content.order)))
        self.level = max(0, min(int(level), len(TARGET_LEVELS_MS) - 1))

    @property
    def complete(self) -> bool:
        return self.unlocked_count >= len(self.content.order)

    @property
    def target_ms(self) -> float:
        """The average time per key to reach at the current level."""

        return TARGET_LEVELS_MS[self.level] if self.complete else TARGET_INTERVAL_MS

    def unlocked(self) -> tuple[str, ...]:
        return self.content.start + self.content.order[: self.unlocked_count]

    def newest(self) -> str | None:
        if self.unlocked_count <= 0:
            return None
        return self.content.order[self.unlocked_count - 1]

    def try_unlock(self, stats: KeyStats) -> str | None:
        if self.complete:
            return None
        if not all(is_mastered(sid, stats) for sid in self.unlocked()):
            return None
        self.unlocked_count += 1
        return self.newest()

    def try_level_up(self, stats: KeyStats) -> bool:
        """Raise the pace once every key is open and most of them keep it."""

        keys = self.unlocked()
        if not keys or not self.complete or self.level + 1 >= len(TARGET_LEVELS_MS):
            return False
        kept = sum(is_mastered(sid, stats, self.target_ms) for sid in keys)
        if kept < LEVEL_SHARE * len(keys):
            return False
        self.level += 1
        return True
