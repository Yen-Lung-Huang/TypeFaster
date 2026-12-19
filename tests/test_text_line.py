from __future__ import annotations

from PySide6.QtGui import QColor

from typefaster.core.adaptive.corpus import parse_english, parse_zhuyin
from typefaster.core.adaptive.generator import Prompt
from typefaster.gui.text_line import TextLine, build_cells


def _prompt(entry) -> Prompt:
    return Prompt(entry.kind, entry.targets, entry.groups)


def test_english_is_one_cell_per_key() -> None:
    cells = build_cells(_prompt(parse_english("go on", "sentence")), 3)
    assert [c.text for c in cells] == ["g", "o", " ", "o", "n"]
    assert [c.state for c in cells] == ["done", "done", "done", "current", "todo"]
    assert all(c.ruby == () for c in cells)


def test_zhuyin_is_one_cell_per_character_with_its_reading() -> None:
    cells = build_cells(_prompt(parse_zhuyin("媽好\tㄇㄚ ㄏㄠˇ", "word")), 4)
    assert [c.text for c in cells] == ["媽", "好"]
    assert cells[0].ruby == ("ㄇ", "ㄚ", "ˉ") and cells[0].state == "done"
    assert cells[1].ruby == ("ㄏ", "ㄠ", "ˇ") and cells[1].state == "current"
    assert cells[1].ruby_done == 1


def test_a_finished_prompt_is_all_done() -> None:
    prompt = _prompt(parse_english("go", "word"))
    assert {c.state for c in build_cells(prompt, 2)} == {"done"}


def test_current_cell_stays_visible_in_a_narrow_widget(qapp) -> None:
    line = TextLine()
    line.resize(260, 90)
    line.set_colors(QColor("#111"), QColor("#888"), QColor("#06f"), QColor("#f00"))
    prompt = _prompt(
        parse_english(
            "the quick brown fox jumps over the lazy dog again and again", "sentence"
        )
    )
    for position in (0, 20, len(prompt.targets) - 1):
        line.set_prompt(prompt, position)
        rect = line.current_cell_rect()
        assert 0 <= rect.left() and rect.right() <= line.width()
    assert not line.grab().toImage().isNull()


def test_short_text_is_centred_and_error_flash_recovers(qapp) -> None:
    line = TextLine()
    line.resize(900, 90)
    line.set_colors(QColor("#111"), QColor("#888"), QColor("#06f"), QColor("#f00"))
    line.set_prompt(_prompt(parse_english("as", "word")), 0)
    assert 380 < line.current_cell_rect().center().x() < 470
    line.flash_error()
    assert line.error_active is True
    line.clear_error()
    assert line.error_active is False
