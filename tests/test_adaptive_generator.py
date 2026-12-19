from __future__ import annotations

import random

from typefaster.core.adaptive.content import get_content
from typefaster.core.adaptive.corpus import parse_english
from typefaster.core.adaptive.generator import (
    _as_prompt,
    _rested,
    key_weight,
    next_prompt,
    preferred_keys,
)
from typefaster.core.adaptive.stats import MIN_SAMPLES, KeyStats, stat_id


def _typeable(prompt, unlocked) -> bool:
    return all(stat_id(t) in set(unlocked) | {" "} for t in prompt.targets)


def test_a_new_player_gets_something_typeable_on_the_home_row() -> None:
    unlocked = get_content("english").start
    rng = random.Random(1)
    for _ in range(200):
        prompt = next_prompt("english", unlocked, KeyStats(), rng)
        assert prompt.targets and _typeable(prompt, unlocked)
        assert sum(g.length for g in prompt.groups) == len(prompt.targets)


def test_two_keys_still_produce_a_prompt() -> None:
    prompt = next_prompt("zhuyin", ("ㄇ", "ㄠ"), KeyStats(), random.Random(2))
    assert prompt.kind == "drill" and set(prompt.targets) <= {"ㄇ", "ㄠ"}


def test_weak_and_new_keys_weigh_more() -> None:
    stats = KeyStats()
    for _ in range(MIN_SAMPLES):
        stats.record("a", True, 200.0)
        stats.record("s", False, None)
    assert key_weight("s", stats) > key_weight("a", stats)
    assert key_weight("d", stats) > key_weight("a", stats)  # never practised


def test_weak_key_shows_up_more_often() -> None:
    unlocked = get_content("english").start
    stats = KeyStats()
    for sid in unlocked:
        for _ in range(MIN_SAMPLES):
            stats.record(sid, sid != "f", 200.0)
    rng = random.Random(3)
    text = "".join(
        "".join(next_prompt("english", unlocked, stats, rng).targets)
        for _ in range(300)
    )
    assert text.count("f") > text.count("d")


def test_sentences_appear_once_letters_and_punctuation_are_unlocked() -> None:
    content = get_content("english")
    unlocked = content.start + content.order[: content.order.index("?") + 1]
    rng = random.Random(4)
    kinds = {next_prompt("english", unlocked, KeyStats(), rng).kind for _ in range(200)}
    assert "sentence" in kinds and "passage" not in kinds


def test_capitals_are_lowered_until_unlocked() -> None:
    content = get_content("english")
    unlocked = content.start + content.order[: content.order.index("?") + 1]
    rng = random.Random(5)
    for _ in range(200):
        prompt = next_prompt("english", unlocked, KeyStats(), rng)
        assert not any(t.isupper() for t in prompt.targets)


def test_passages_appear_when_everything_is_unlocked() -> None:
    content = get_content("english")
    rng = random.Random(6)
    everything = content.start + content.order
    kinds = {
        next_prompt("english", everything, KeyStats(), rng).kind for _ in range(400)
    }
    assert "passage" in kinds


def test_a_newly_unlocked_rare_key_gets_enough_practice() -> None:
    # '[' is rare in real code; without help it would never reach MIN_SAMPLES.
    content = get_content("code")
    unlocked = content.start + content.order[: content.order.index("[") + 1]
    stats = KeyStats()
    for sid in unlocked:
        if sid != "[":
            for _ in range(MIN_SAMPLES):
                stats.record(sid, True, 200.0)
    rng = random.Random(8)
    typed = "".join(
        "".join(next_prompt("code", unlocked, stats, rng).targets) for _ in range(20)
    )
    assert typed.count("[") >= MIN_SAMPLES


def test_a_new_key_missing_from_the_corpus_is_still_drilled() -> None:
    unlocked = (*get_content("english").start, "ㄅ")  # nothing in the corpus has it
    stats = KeyStats()
    for sid in get_content("english").start:
        for _ in range(MIN_SAMPLES):
            stats.record(sid, True, 200.0)
    rng = random.Random(9)
    typed = "".join(
        "".join(next_prompt("english", unlocked, stats, rng).targets) for _ in range(20)
    )
    assert typed.count("ㄅ") >= MIN_SAMPLES


def _all_unlocked(content_id: str) -> tuple[str, ...]:
    content = get_content(content_id)
    return content.start + content.order


def test_a_line_does_not_come_straight_back() -> None:
    unlocked, stats, rng = _all_unlocked("english"), KeyStats(), random.Random(11)
    for sid in unlocked:  # no key is new, so every prompt comes from a full pool
        for _ in range(MIN_SAMPLES):
            stats.record("A" if sid == "UPPER" else sid, True, 200.0)
    recent: list[tuple[str, ...]] = []
    for _ in range(60):
        prompt = next_prompt("english", unlocked, stats, rng, recent=recent)
        assert not set(prompt.sources) & set(recent[-30:])
        assert len(set(prompt.sources)) == len(prompt.sources)
        recent.extend(prompt.sources)


def test_a_tiny_pool_is_still_usable_when_everything_was_seen() -> None:
    unlocked = get_content("english").start
    stats, rng = KeyStats(), random.Random(12)
    recent: list[tuple[str, ...]] = []
    for _ in range(80):
        prompt = next_prompt("english", unlocked, stats, rng, recent=recent)
        assert prompt.targets
        recent.extend(prompt.sources)


def test_drills_are_not_remembered_as_lines() -> None:
    prompt = next_prompt("zhuyin", ("ㄇ", "ㄠ"), KeyStats(), random.Random(2))
    assert prompt.kind == "drill" and prompt.sources == ()


def test_a_key_due_for_review_weighs_more() -> None:
    stats = KeyStats()
    for sid in "ab":
        for _ in range(MIN_SAMPLES):
            stats.record(sid, True, 200.0, day=50)
    stats.record("b", True, 200.0, day=53)
    assert key_weight("a", stats, day=53) > key_weight("b", stats, day=53)
    assert key_weight("a", stats) == key_weight("b", stats)


def test_sentence_length_follows_the_players_speed() -> None:
    def typical_length(gap: float) -> float:
        stats = KeyStats()
        unlocked = _all_unlocked("english")
        for sid in unlocked:
            for _ in range(MIN_SAMPLES):
                stats.record(sid if sid != "UPPER" else "A", True, gap, day=1)
        rng = random.Random(13)
        lengths = []
        for _ in range(1500):
            prompt = next_prompt("english", unlocked, stats, rng, day=1)
            if prompt.kind == "sentence":
                lengths.append(len(prompt.targets))
                if len(lengths) == 150:
                    break
        assert len(lengths) == 150
        return sum(lengths) / len(lengths)

    assert preferred_keys(KeyStats()) == 20.0
    assert typical_length(500.0) < typical_length(140.0) - 8


def test_a_weak_transition_increases_the_weight_of_that_order(monkeypatch) -> None:
    # Both lines have identical key frequencies and length.
    entries = [
        parse_english(word, "sentence")
        for word in (
            "stop",
            "pots",
            "post",
            "tops",
            "spot",
            "opts",
            "pot",
            "top",
            "so",
            "to",
        )
    ]
    monkeypatch.setattr(
        "typefaster.core.adaptive.generator.load_corpus", lambda _: entries
    )
    stats = KeyStats()
    for sid in _all_unlocked("code"):
        for _ in range(MIN_SAMPLES):
            stats.record(sid, True, 200)
    for _ in range(8):
        stats.record("t", False, None, previous="s")
    # Restore single-key mastery without changing the pair history.
    for _ in range(30):
        stats.record("t", True, 200)

    class Capture(random.Random):
        def choices(self, population, weights):
            assert population == entries
            assert weights[0] > weights[1]
            return [population[0]]

    prompt = next_prompt("code", _all_unlocked("code"), stats, Capture(1))
    assert prompt.sources == (tuple("stop"),)


def test_recent_limit_and_single_line_sources() -> None:
    entries = [parse_english(word, "sentence") for word in ("one", "two", "three")]
    recent = [e.targets for e in entries]
    assert _rested(entries, recent, ()) == entries[:2]
    assert _rested(entries[:1], recent, entries[:1]) == entries[:1]
    for kind in ("sentence", "passage"):
        entry = parse_english("one two", kind)
        assert _as_prompt(entry).sources == (entry.targets,)


def test_a_rare_key_still_gets_focus_after_two_slips() -> None:
    unlocked = _all_unlocked("code")
    stats = KeyStats()
    for sid in unlocked:
        for i in range(30):
            stats.record(sid, sid != "[" or i > 1, 200)
    rng = random.Random(4)
    assert (
        sum(
            next_prompt("code", unlocked, stats, rng).targets.count("[")
            for _ in range(30)
        )
        >= MIN_SAMPLES
    )


def test_code_is_never_lowercased_to_fit_the_unlocked_keys(monkeypatch) -> None:
    entries = [parse_english("None", "word")] * 30
    monkeypatch.setattr(
        "typefaster.core.adaptive.generator.load_corpus", lambda _: entries
    )
    keys = get_content("code").start
    stats = KeyStats()
    for sid in keys:
        for _ in range(MIN_SAMPLES):
            stats.record(sid, True, 200)
    assert next_prompt("code", keys, stats, random.Random(1)).kind == "drill"
