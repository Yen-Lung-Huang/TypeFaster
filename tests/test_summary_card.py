from __future__ import annotations

from PySide6.QtWidgets import QWidget

from typefaster.core.adaptive import RoundSummary
from typefaster.gui.app import THEMES
from typefaster.gui.summary_card import SummaryCard, comparison, heat_color, trend

THEME = THEMES["light"]


def _rounds(*speeds: float) -> list[dict]:
    return [{"speed": s, "accuracy": 0.9, "unit": "wpm", "content": "english"} for s in speeds]


def test_trend_keeps_the_last_twenty() -> None:
    assert trend(_rounds(*range(30))) == [float(n) for n in range(10, 30)]
    assert trend([]) == []


def test_comparison_needs_an_earlier_round() -> None:
    assert comparison([]) == (None, None)
    assert comparison(_rounds(30)) == (None, None)
    assert comparison(_rounds(40, 30, 36)) == (6.0, -4.0)
    assert comparison(_rounds(30, 36)) == (6.0, 6.0)


def test_heat_colour_runs_from_wrong_to_correct() -> None:
    assert heat_color(None, THEME).name() == THEME["key"]
    assert heat_color(1.0, THEME).name() == THEME["correct"]
    assert heat_color(0.5, THEME).name() == THEME["wrong"]
    middle = heat_color(0.825, THEME).name()
    assert middle not in (THEME["correct"], THEME["wrong"])


def _card(qapp) -> SummaryCard:
    host = QWidget()
    host.resize(1280, 800)
    card = SummaryCard(host)
    card._host = host  # keep the parent alive for the test
    return card


def test_first_round_shows_no_comparison(qapp) -> None:
    card = _card(qapp)
    summary = RoundSummary("english", 60.0, 31.4, "wpm", 0.957, 157, 164, (), ())
    card.show_summary(summary, _rounds(31.4), {}, THEME)
    assert card.speed_label.text() == "31 WPM"
    assert card.accuracy_label.text() == "正確率 96%"
    assert card.compare_label.text() == "第一回合，之後會顯示進步幅度"
    assert card.weakest_label.text() == "沒有特別弱的鍵"
    assert card.unlocked_label.isHidden() and card.notice_label.isHidden()
    assert not card.grab().toImage().isNull()


def test_later_round_shows_deltas_weak_keys_and_unlock(qapp) -> None:
    card = _card(qapp)
    summary = RoundSummary("zhuyin", 60.0, 120.0, "kpm", 0.9, 108, 120, ("ㄇ", " ", "UPPER"), ("ㄧ",))
    card.show_summary(summary, _rounds(100, 130, 120), {"a": 0.6}, THEME, notice="進度無法存檔")
    assert card.speed_label.text() == "120 鍵/分"
    assert card.compare_label.text() == "比上一回合 -10　距個人最佳 -10"
    assert card.weakest_label.text() == "還弱的鍵：ㄇ、空白鍵、大寫"
    assert card.unlocked_label.text() == "解鎖新鍵：ㄧ" and not card.unlocked_label.isHidden()
    assert card.notice_label.text() == "進度無法存檔"


def test_new_best_is_called_out(qapp) -> None:
    card = _card(qapp)
    summary = RoundSummary("english", 60.0, 36.0, "wpm", 0.97, 180, 186, (), ())
    card.show_summary(summary, _rounds(30, 36), {}, THEME)
    assert card.compare_label.text() == "比上一回合 +6　個人最佳"


def test_speed_threshold_is_visible_on_the_card(qapp) -> None:
    card = _card(qapp)
    summary = RoundSummary("english", 60, 15, "wpm", 1, 75, 75, ("a",), (), slow=("a",))
    card.show_summary(summary, _rounds(15), {}, THEME)
    assert "需加快：a" in card.weakest_label.text()
    assert "600 毫秒" in card.weakest_label.text()
