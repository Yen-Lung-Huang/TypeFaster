from __future__ import annotations

import pytest

from typefaster.core.adaptive import CustomSession, KeyStats, parse_text
from typefaster.core.layout import build_key_guide


def test_text_is_reduced_to_keys_that_exist() -> None:
    parsed = parse_text("\u201cHi\u201d \u2014 it\u2019s\u2026\n\n\tif x:\n    y = 1\n中文 line\n")
    assert parsed.lines == ('"Hi" - it\'s...', "if x:", "y = 1")
    assert parsed.skipped == 1
    for line in parsed.lines:
        for character in line:
            build_key_guide(character)


def test_long_lines_are_split_between_words() -> None:
    text = "word " * 60
    lines = parse_text(text).lines
    assert len(lines) > 1 and all(len(line) <= 80 for line in lines)
    assert " ".join(lines) == text.strip()


def test_nothing_typeable_gives_no_lines() -> None:
    assert parse_text("").lines == () and parse_text("只有中文").lines == ()
    with pytest.raises(ValueError):
        CustomSession((), KeyStats())


def _type(session: CustomSession, count: int, now: float) -> float:
    for _ in range(count):
        now += 0.2
        guide = session.current_guide
        assert session.submit(session.current_target, guide.shift_key_id, now).correct
    return now


def test_lines_come_in_order_and_wrap_around() -> None:
    session = CustomSession(("ab", "Cd", "ef"), KeyStats())
    seen = []
    now = 0.0
    for _ in range(4):
        seen.append("".join(session.prompt.targets))
        session.upcoming(3)
        now = _type(session, 2, now)
    assert seen == ["ab", "Cd", "ef", "ab"]


def test_the_next_round_goes_on_where_the_last_one_stopped() -> None:
    session = CustomSession(("ab", "cd", "ef"), KeyStats())
    _type(session, 3, 0.0)
    session.upcoming(3)
    summary = session.expire(100.0)
    assert summary.content_id == "custom" and summary.unlocked == ()
    session.next_round()
    assert session.line == 1 and "".join(session.prompt.targets) == "cd"
    again = CustomSession(("ab", "cd", "ef"), KeyStats(), first=session.line)
    assert "".join(again.prompt.targets) == "cd"
