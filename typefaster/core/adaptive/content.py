"""What each practice content starts with and unlocks, in order."""

from __future__ import annotations

from dataclasses import dataclass

from typefaster.core.adaptive.stats import MIN_SAMPLES, KeyStats

CONTENTS = ("english", "zhuyin", "code")
MASTERY = 0.95
# A key also has to be quick before the next one opens: on average no more
# than this long after the key before it (600 ms is about 20 words a minute).
TARGET_INTERVAL_MS = 600.0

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
}


def get_content(content_id: str) -> Content:
    try:
        return _BY_ID[content_id]
    except KeyError:
        raise ValueError(f"unsupported content: {content_id!r}") from None


def is_mastered(sid: str, stats: KeyStats) -> bool:
    return (
        stats.samples(sid) >= MIN_SAMPLES
        and stats.accuracy(sid) >= MASTERY
        and not is_slow(sid, stats)
    )


def is_slow(sid: str, stats: KeyStats) -> bool:
    """Practised enough to judge, yet not reached quickly enough."""

    if stats.samples(sid) < MIN_SAMPLES:
        return False
    interval = stats.interval_ms(sid)
    return interval is None or interval > TARGET_INTERVAL_MS


class Progress:
    """How far one content's unlock order has been opened up."""

    def __init__(self, content_id: str, unlocked_count: int = 0) -> None:
        self.content = get_content(content_id)
        self.content_id = content_id
        self.unlocked_count = max(0, min(int(unlocked_count), len(self.content.order)))

    def unlocked(self) -> tuple[str, ...]:
        return self.content.start + self.content.order[: self.unlocked_count]

    def newest(self) -> str | None:
        if self.unlocked_count <= 0:
            return None
        return self.content.order[self.unlocked_count - 1]

    def try_unlock(self, stats: KeyStats) -> str | None:
        if self.unlocked_count >= len(self.content.order):
            return None
        if not all(is_mastered(sid, stats) for sid in self.unlocked()):
            return None
        self.unlocked_count += 1
        return self.newest()
