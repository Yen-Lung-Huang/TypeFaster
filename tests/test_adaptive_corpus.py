from __future__ import annotations

import pytest

from typefaster.core.adaptive.corpus import load_corpus, parse_english, parse_zhuyin
from typefaster.core.layout import ZHUYIN_MAPPING, build_key_guide

MINIMUMS = {
    "english": {"word": 300, "sentence": 60, "passage": 10},
    "zhuyin": {"word": 200, "sentence": 60},
    "code": {"word": 100, "sentence": 60},
}


def test_english_words_become_groups_with_their_trailing_space() -> None:
    entry = parse_english("go far", "sentence")
    assert entry.targets == ("g", "o", " ", "f", "a", "r")
    assert [(g.label, g.start, g.length) for g in entry.groups] == [
        ("go", 0, 3),
        ("far", 3, 3),
    ]


def test_zhuyin_first_tone_is_typed_with_space() -> None:
    entry = parse_zhuyin("媽媽\tㄇㄚ ㄇㄚ˙", "word")
    assert entry.targets == ("ㄇ", "ㄚ", " ", "ㄇ", "ㄚ", "˙")
    assert [(g.label, g.start, g.length) for g in entry.groups] == [
        ("媽", 0, 3),
        ("媽", 3, 3),
    ]


def test_zhuyin_syllable_count_must_match_the_characters() -> None:
    with pytest.raises(ValueError):
        parse_zhuyin("你好\tㄋㄧˇ", "word")


@pytest.mark.parametrize("content_id", MINIMUMS)
def test_corpus_is_large_enough_and_fully_typeable(content_id: str) -> None:
    entries = load_corpus(content_id)
    for kind, minimum in MINIMUMS[content_id].items():
        assert sum(e.kind == kind for e in entries) >= minimum
    for entry in entries:
        assert entry.targets and entry.groups
        assert sum(g.length for g in entry.groups) == len(entry.targets)
        for target in entry.targets:
            build_key_guide(target)


def test_zhuyin_corpus_only_uses_layout_symbols() -> None:
    allowed = set(ZHUYIN_MAPPING.values()) | {" "}
    for entry in load_corpus("zhuyin"):
        assert set(entry.targets) <= allowed


@pytest.mark.parametrize("content_id", MINIMUMS)
def test_no_duplicate_lines_and_valid_syllables(content_id: str) -> None:
    import re

    seen = set()
    for entry in load_corpus(content_id):
        labels = tuple(g.label for g in entry.groups)
        assert labels not in seen
        seen.add(labels)
        if content_id == "zhuyin":
            for group in entry.groups:
                keys = entry.targets[group.start : group.start + group.length]
                assert len(keys) >= 2
                assert re.fullmatch(r"[ㄅ-ㄙ]?[ㄧㄨㄩ]?[ㄚ-ㄦ]?[ˊˇˋ˙ ]", "".join(keys))
