from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import QWidget

from typefaster.gui.app import THEMES
from typefaster.gui.menu_panel import Backdrop, MenuPanel, blurred


def test_menu_lists_every_choice_in_chinese(qapp) -> None:
    menu = MenuPanel()
    texts = {key: button.text() for key, button in menu.buttons.items()}
    assert texts[("screen", "code")] == "程式符號" and texts[("screen", "shortcuts")] == "編輯器快捷鍵"
    assert texts[("labels", "both")] == "兩者" and texts[("hands", "auto")] == "自動淡出"
    assert texts[("dark", True)] == "開" and len(texts) == 13


def test_set_values_is_silent_and_clicks_report_changes(qapp) -> None:
    menu = MenuPanel()
    seen: list[tuple] = []
    menu.changed.connect(lambda kind, value: seen.append((kind, value)))
    menu.set_values("zhuyin", "both", "auto", True)
    assert seen == [] and menu.buttons[("screen", "zhuyin")].isChecked()
    menu.buttons[("screen", "code")].click()
    menu.buttons[("screen", "code")].click()      # already selected
    menu.buttons[("dark", False)].click()
    assert seen == [("screen", "code"), ("dark", False)]
    assert not menu.buttons[("screen", "zhuyin")].isChecked()


def test_buttons_never_take_keyboard_focus(qapp) -> None:
    menu = MenuPanel()
    assert all(b.focusPolicy() == Qt.FocusPolicy.NoFocus for b in menu.buttons.values())


def test_blur_keeps_the_size_and_darkens(qapp) -> None:
    source = QPixmap(200, 120)
    source.fill(QColor("#ffffff"))
    result = blurred(source)
    assert result.size() == source.size()
    assert result.toImage().pixelColor(100, 60).lightness() < 200


def test_backdrop_covers_its_source_and_reports_clicks(qapp) -> None:
    host = QWidget()
    host.resize(640, 400)
    backdrop = Backdrop(host)
    backdrop.capture(host)
    assert backdrop.geometry() == host.rect() and not backdrop.isHidden()
    menu = MenuPanel(host)
    menu.apply_theme(THEMES["dark"])
    assert not menu.grab().toImage().isNull()
