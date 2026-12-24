"""Chooses what to type next, leaning on the keys that need the work."""

from __future__ import annotations

import math
import random
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from functools import cache
from itertools import pairwise

from typefaster.core.adaptive.content import (
    TARGET_INTERVAL_MS,
    get_content,
    is_mastered,
)
from typefaster.core.adaptive.corpus import Entry, Group, load_corpus
from typefaster.core.adaptive.stats import MIN_SAMPLES, KeyStats, stat_id

_MIN_SENTENCES = 10
_MIN_WORDS = 30
_WORDS_PER_RUN = 5
_DRILL_GROUPS = 4
_FOCUS_CHANCE = 0.6
# Sentences are preferred near the length the player types in this long.
_SENTENCE_SECONDS = 10.0
_SENTENCE_KEYS = (12.0, 90.0)
_DEFAULT_SENTENCE_KEYS = 20.0


@dataclass(frozen=True)
class Prompt:
    kind: str
    targets: tuple[str, ...]
    groups: tuple[Group, ...]
    # The corpus lines this prompt was made from, so they can be kept from
    # coming straight back.
    sources: tuple[tuple[str, ...], ...] = ()


def key_weight(sid: str, stats: KeyStats, day: int | None = None) -> float:
    """How much a key needs practice.

    Inaccurate, slow and new keys weigh more, and so do keys that have not
    been practised for as long as their review interval.
    """

    weight = 1.0 + 4.0 * (1.0 - stats.accuracy(sid)) if stats.samples(sid) else 1.0
    interval, typical = stats.interval_ms(sid), stats.median_interval_ms()
    if interval is not None and typical:
        weight += 2.0 * min(1.0, max(0.0, interval / typical - 1.0))
    if stats.samples(sid) < MIN_SAMPLES:
        weight += 2.0
    return weight + 2.0 * stats.due(sid, day)


def preferred_keys(stats: KeyStats) -> float:
    """The sentence length, in keys, that suits the player's current speed."""

    typical = stats.median_interval_ms()
    if not typical:
        return _DEFAULT_SENTENCE_KEYS
    low, high = _SENTENCE_KEYS
    return min(high, max(low, _SENTENCE_SECONDS * 1000.0 / typical))


def next_prompt(
    content_id: str,
    unlocked: Collection[str],
    stats: KeyStats,
    rng: random.Random,
    day: int | None = None,
    recent: Sequence[tuple[str, ...]] = (),
    target_ms: float = TARGET_INTERVAL_MS,
) -> Prompt:
    """The next thing to type.

    ``recent`` lists the sources of earlier prompts, oldest first; they are
    held back for as long as the pool has enough other lines.
    """

    content = get_content(content_id)
    allowed = set(unlocked) | {" "}
    weights: dict[str, float] = {}

    def weight_of(target: str) -> float:
        sid = stat_id(target)
        if sid not in weights:
            weights[sid] = 1.0 if sid == " " else key_weight(sid, stats, day)
        return weights[sid]

    needs: dict[tuple[str, str], float] = {}

    def need_of(previous: str, target: str) -> float:
        pair = (stat_id(previous), stat_id(target))
        if pair not in needs:
            needs[pair] = stats.pair_need(*pair)
        return needs[pair]

    length = preferred_keys(stats)

    scores: dict[int, float] = {}

    def score(entry: Entry) -> float:
        # Entries live as long as this call, so their identity is a safe key.
        known = scores.get(id(entry))
        if known is None:
            known = scores[id(entry)] = _score(entry)
        return known

    def _score(entry: Entry) -> float:
        keys = entry.targets
        value = sum(weight_of(t) for t in keys) / len(keys)
        if len(keys) > 1:
            # Divided by the root of the length, not the length: one weak
            # transition should still count in a long line.
            needed = sum(need_of(a, b) for a, b in pairwise(keys))
            value += needed / math.sqrt(len(keys) - 1)
        if entry.kind == "sentence":
            off = (len(keys) - length) / length
            value /= 1.0 + 3.0 * off * off
        return value

    pools: dict[str, list[Entry]] = {"word": [], "sentence": [], "passage": []}
    for entry in entries_for(content_id, allowed):
        pools[entry.kind].append(entry)

    def pick(entries: Sequence[Entry], used: Collection[Entry] = ()) -> Entry:
        entries = _rested(entries, recent, used)
        return rng.choices(entries, weights=[score(e) for e in entries])[0]

    def run_of(entries: Sequence[Entry]) -> Prompt:
        words: list[Entry] = []
        for _ in range(_WORDS_PER_RUN):
            pool = entries if len(words) < len(entries) else pools["word"]
            words.append(pick(pool, words))
        return joined("word", words, spaced=content_id != "zhuyin")

    def word_run() -> Prompt:
        return run_of(pools["word"])

    def drill(focus: str | None = None) -> Prompt:
        keys = sorted(sid for sid in allowed if sid not in (" ", "UPPER"))
        scores = [weight_of(sid) for sid in keys]
        groups = []
        for _ in range(_DRILL_GROUPS):
            letters = rng.choices(keys, weights=scores, k=rng.randint(2, 5))
            if focus is not None:
                letters[rng.randrange(len(letters))] = focus
            groups.append("".join(letters))
        entries = [Entry("word", tuple(g), (Group(g, 0, len(g)),)) for g in groups]
        return joined("drill", entries, spaced=content_id != "zhuyin")

    # Rare keys also need focused practice after a slip in a full window.
    pending = sorted(
        sid for sid in allowed if sid != " " and not is_mastered(sid, stats, target_ms)
    )
    if pending and rng.random() < _FOCUS_CHANCE:
        focus = rng.choice(pending)
        for kind in ("word", "sentence"):
            having = [
                entry
                for entry in pools[kind]
                if any(stat_id(target) == focus for target in entry.targets)
            ]
            if len(having) >= 3:
                if kind == "sentence":
                    return _as_prompt(pick(having))
                return run_of(having)
        if focus != "UPPER":
            return drill(focus)

    roll = rng.random()
    if len(pools["sentence"]) >= _MIN_SENTENCES:
        everything = allowed >= set(content.order)
        if roll < 0.1 and everything and pools["passage"]:
            return _as_prompt(pick(pools["passage"]))
        if roll < 0.3 and pools["word"]:
            return word_run()
        return _as_prompt(pick(pools["sentence"]))
    if len(pools["word"]) >= _MIN_WORDS and roll < 0.8:
        return word_run()
    return drill()


def entries_for(content_id: str, unlocked: Collection[str]) -> tuple[Entry, ...]:
    """The corpus lines that need no key outside ``unlocked`` and the space."""

    allowed = set(unlocked) | {" "}
    lower = content_id == "english" and "UPPER" not in allowed
    corpus = _lowercase_english() if lower else load_corpus(content_id)
    return tuple(
        entry
        for entry in corpus
        if all(stat_id(target) in allowed for target in entry.targets)
    )


def _rested(
    entries: Sequence[Entry],
    recent: Sequence[tuple[str, ...]],
    used: Collection[Entry],
) -> Sequence[Entry]:
    """``entries`` without the most recently used ones.

    At most half of a pool is held back, newest first, so a small pool still
    has something to offer.
    """

    held = {entry.targets for entry in used}
    limit = len(entries) // 2
    if len(held) < limit:
        available = {entry.targets for entry in entries}
        for targets in reversed(recent):
            if targets in available:
                held.add(targets)
                if len(held) >= limit:
                    break
    rested = [entry for entry in entries if entry.targets not in held]
    return rested or entries


def _as_prompt(entry: Entry) -> Prompt:
    return Prompt(entry.kind, entry.targets, entry.groups, (entry.targets,))


@cache
def _lowercase_english() -> tuple[Entry, ...]:
    # Code is case-sensitive. Keep it out of the pool until typeable.
    return tuple(_lowered(entry) for entry in load_corpus("english"))


def _lowered(entry: Entry) -> Entry:
    return Entry(
        entry.kind,
        tuple(target.lower() for target in entry.targets),
        tuple(Group(g.label.lower(), g.start, g.length) for g in entry.groups),
    )


def joined(kind: str, entries: Sequence[Entry], spaced: bool) -> Prompt:
    """Entries end to end, with a space after all but the last when ``spaced``."""

    targets: list[str] = []
    groups: list[Group] = []
    for index, entry in enumerate(entries):
        offset = len(targets)
        targets.extend(entry.targets)
        moved = [Group(g.label, g.start + offset, g.length) for g in entry.groups]
        if spaced and index < len(entries) - 1:
            targets.append(" ")
            last = moved[-1]
            moved[-1] = Group(last.label, last.start, last.length + 1)
        groups.extend(moved)
    sources = () if kind == "drill" else tuple(entry.targets for entry in entries)
    return Prompt(kind, tuple(targets), tuple(groups), sources)
