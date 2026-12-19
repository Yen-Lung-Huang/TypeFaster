"""The bundled practice texts, turned into sequences of keys to press."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from pathlib import Path

from typefaster.core.adaptive.content import get_content

_DATA = Path(__file__).parent / "data"
_TONES = "ˊˇˋ˙"

# file name -> (kind, has comment lines).  Code files have no comment syntax:
# a leading "#" there is something to type.
_FILES = {
    "english": (
        ("english_words.txt", "word", True),
        ("english_sentences.txt", "sentence", True),
        ("english_passages.txt", "passage", True),
    ),
    "zhuyin": (
        ("zhuyin_words.txt", "word", True),
        ("zhuyin_sentences.txt", "sentence", True),
    ),
    "code": (
        ("code_tokens.txt", "word", False),
        ("code_snippets.txt", "sentence", False),
    ),
}


@dataclass(frozen=True)
class Group:
    """One displayed unit (a word, or a Chinese character) and its keys."""

    label: str
    start: int
    length: int


@dataclass(frozen=True)
class Entry:
    kind: str
    targets: tuple[str, ...]
    groups: tuple[Group, ...]


def parse_english(line: str, kind: str) -> Entry:
    words = line.split()
    if not words:
        raise ValueError("empty line")
    targets: list[str] = []
    groups: list[Group] = []
    for index, word in enumerate(words):
        start = len(targets)
        targets.extend(word)
        if index < len(words) - 1:
            targets.append(" ")
        groups.append(Group(word, start, len(targets) - start))
    return Entry(kind, tuple(targets), tuple(groups))


def parse_zhuyin(line: str, kind: str) -> Entry:
    text, separator, reading = line.partition("\t")
    syllables = reading.split()
    if not separator or not text or len(syllables) != len(text):
        raise ValueError(f"zhuyin does not match the characters: {line!r}")
    targets: list[str] = []
    groups: list[Group] = []
    for character, syllable in zip(text, syllables):
        start = len(targets)
        targets.extend(syllable)
        if syllable[-1] not in _TONES:
            targets.append(" ")  # first tone is typed with the space bar
        groups.append(Group(character, start, len(targets) - start))
    return Entry(kind, tuple(targets), tuple(groups))


@cache
def load_corpus(content_id: str) -> tuple[Entry, ...]:
    get_content(content_id)  # rejects unknown ids
    parse = parse_zhuyin if content_id == "zhuyin" else parse_english
    entries: list[Entry] = []
    for name, kind, comments in _FILES[content_id]:
        text = (_DATA / name).read_text(encoding="utf-8")
        for raw in text.splitlines():
            line = raw.strip()
            if not line or (comments and line.startswith("#")):
                continue
            entries.append(parse(line, kind))
    return tuple(entries)
