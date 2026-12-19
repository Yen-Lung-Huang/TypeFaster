from __future__ import annotations

import random

from typefaster.core.adaptive.content import get_content
from typefaster.core.adaptive.generator import key_weight, next_prompt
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
