"""Chooses what to type next, leaning on the keys that need the work."""

from __future__ import annotations

import random
from collections.abc import Collection, Sequence
from dataclasses import dataclass

from typefaster.core.adaptive.content import get_content
from typefaster.core.adaptive.corpus import Entry, Group, load_corpus
from typefaster.core.adaptive.stats import MIN_SAMPLES, KeyStats, stat_id

_MIN_SENTENCES = 10
_MIN_WORDS = 30
_WORDS_PER_RUN = 5
_DRILL_GROUPS = 4
_FOCUS_CHANCE = 0.6


@dataclass(frozen=True)
class Prompt:
    kind: str
    targets: tuple[str, ...]
    groups: tuple[Group, ...]


def key_weight(sid: str, stats: KeyStats) -> float:
    """How much a key needs practice: inaccurate, slow and new keys weigh more."""

    weight = 1.0 + 4.0 * (1.0 - stats.accuracy(sid)) if stats.samples(sid) else 1.0
    interval, typical = stats.interval_ms(sid), stats.median_interval_ms()
    if interval is not None and typical:
        weight += 2.0 * min(1.0, max(0.0, interval / typical - 1.0))
    if stats.samples(sid) < MIN_SAMPLES:
        weight += 2.0
    return weight


def next_prompt(
    content_id: str,
    unlocked: Collection[str],
    stats: KeyStats,
    rng: random.Random,
) -> Prompt:
    content = get_content(content_id)
    allowed = set(unlocked) | {" "}
    lower = content_id != "zhuyin" and "UPPER" not in allowed
    weights: dict[str, float] = {}

    def weight_of(target: str) -> float:
        sid = stat_id(target)
        if sid not in weights:
            weights[sid] = 1.0 if sid == " " else key_weight(sid, stats)
        return weights[sid]

    pools: dict[str, list[Entry]] = {"word": [], "sentence": [], "passage": []}
    for entry in load_corpus(content_id):
        if lower:
            entry = _lowered(entry)
        if all(stat_id(target) in allowed for target in entry.targets):
            pools[entry.kind].append(entry)

    def pick(entries: Sequence[Entry]) -> Entry:
        scores = [
            sum(weight_of(t) for t in entry.targets) / len(entry.targets)
            for entry in entries
        ]
        return rng.choices(entries, weights=scores)[0]

    def word_run() -> Prompt:
        words = [pick(pools["word"]) for _ in range(_WORDS_PER_RUN)]
        return _joined("word", words, spaced=content_id != "zhuyin")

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
        return _joined("drill", entries, spaced=content_id != "zhuyin")

    # A key that has not been practised enough to be judged gets prompts of
    # its own; otherwise a rare key would never collect the samples it needs
    # and nothing after it could unlock.
    fresh = sorted(
        sid for sid in allowed if sid != " " and stats.samples(sid) < MIN_SAMPLES
    )
    if fresh and rng.random() < _FOCUS_CHANCE:
        focus = rng.choice(fresh)
        for kind in ("word", "sentence"):
            having = [
                entry
                for entry in pools[kind]
                if any(stat_id(target) == focus for target in entry.targets)
            ]
            if len(having) >= 3:
                if kind == "sentence":
                    return _as_prompt(pick(having))
                words = [pick(having) for _ in range(_WORDS_PER_RUN)]
                return _joined("word", words, spaced=content_id != "zhuyin")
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


def _as_prompt(entry: Entry) -> Prompt:
    return Prompt(entry.kind, entry.targets, entry.groups)


def _lowered(entry: Entry) -> Entry:
    return Entry(
        entry.kind,
        tuple(target.lower() for target in entry.targets),
        tuple(Group(g.label.lower(), g.start, g.length) for g in entry.groups),
    )


def _joined(kind: str, entries: Sequence[Entry], spaced: bool) -> Prompt:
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
    return Prompt(kind, tuple(targets), tuple(groups))
