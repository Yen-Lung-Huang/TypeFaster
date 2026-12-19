from __future__ import annotations

import pytest

from typefaster.core.adaptive.content import (
    CONTENTS,
    Progress,
    get_content,
    is_mastered,
)
from typefaster.core.adaptive.stats import MIN_SAMPLES, KeyStats
from typefaster.core.layout import ZHUYIN_MAPPING, build_key_guide


def _master(stats: KeyStats, sids) -> None:
    for sid in sids:
        for _ in range(MIN_SAMPLES):
            stats.record("A" if sid == "UPPER" else sid, True, 200.0)


@pytest.mark.parametrize("content_id", CONTENTS)
def test_every_key_is_listed_once_and_has_a_finger(content_id: str) -> None:
    content = get_content(content_id)
    keys = content.start + content.order
    assert len(keys) == len(set(keys))
    for sid in keys:
        if sid != "UPPER":
            build_key_guide(sid)  # raises if the key is not on the keyboard


def test_english_and_zhuyin_start_on_the_home_row() -> None:
    assert get_content("english").start == tuple("asdfjkl;")
    assert get_content("zhuyin").start == tuple("ㄇㄋㄎㄑㄨㄜㄠㄤ")


def test_zhuyin_covers_every_symbol_on_the_layout() -> None:
    content = get_content("zhuyin")
    assert set(content.start + content.order) == set(ZHUYIN_MAPPING.values())


def test_code_starts_with_letters_and_digits_unlocked() -> None:
    start = set(get_content("code").start)
    assert set("abcdefghijklmnopqrstuvwxyz0123456789") <= start


def test_nothing_unlocks_until_every_key_is_mastered() -> None:
    stats, progress = KeyStats(), Progress("english")
    _master(stats, "asdfjkl")  # ';' still unpractised
    assert progress.try_unlock(stats) is None
    _master(stats, ";")
    assert progress.try_unlock(stats) == "e"
    assert progress.newest() == "e"
    assert progress.try_unlock(stats) is None  # 'e' itself is new


def test_nineteen_good_samples_are_not_enough() -> None:
    stats = KeyStats()
    for _ in range(MIN_SAMPLES - 1):
        stats.record("a", True, 200.0)
    assert not is_mastered("a", stats)


def test_fully_unlocked_content_stops_unlocking() -> None:
    content = get_content("english")
    stats = KeyStats()
    progress = Progress("english", unlocked_count=len(content.order))
    _master(stats, content.start + content.order)
    assert progress.try_unlock(stats) is None


def test_unknown_content_is_rejected() -> None:
    with pytest.raises(ValueError):
        get_content("klingon")
