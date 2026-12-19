from __future__ import annotations

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

from typefaster.core.adaptive.session import HARD_STOP_SECONDS
from typefaster.gui.app import TypeFasterWindow


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def _window(qapp, tmp_path=None):
    clock = Clock()
    path = tmp_path / "profile.json" if tmp_path else None
    window = TypeFasterWindow(path, clock=clock)
    window.resize(1280, 800)
    window.show()
    qapp.processEvents()
    return window, clock


def _key(window, key, text="", repeat=False, modifiers=Qt.KeyboardModifier.NoModifier) -> None:
    event = QKeyEvent(QEvent.Type.KeyPress, key, modifiers, text, repeat)
    QApplication.sendEvent(window, event)


def _char(window, text: str, **kwargs) -> None:
    _key(window, Qt.Key.Key_unknown, text, **kwargs)


def test_no_tabs_and_no_old_controls(qapp) -> None:
    window, _ = _window(qapp)
    for name in ("tabs", "mode_group", "label_group", "hud", "target_label"):
        assert not hasattr(window, name)
    assert window.stack.currentIndex() == 0 and window.menu.isHidden()


def test_correct_key_advances_and_wrong_key_explains(qapp) -> None:
    window, _ = _window(qapp)
    target = window.controller.session.current_target
    wrong = "j" if target != "j" else "f"
    _char(window, wrong)
    assert "應該是" in window.hint_label.text() and window.text_line.error_active
    assert window.canvas.flash_key_id == wrong and window.controller.session.position == 0
    _char(window, target)
    assert window.controller.session.position == 1 and window.hint_label.text() == ""


def test_held_key_repeats_and_ctrl_combos_are_ignored(qapp) -> None:
    window, _ = _window(qapp)
    target = window.controller.session.current_target
    _char(window, target, repeat=True)
    _char(window, target, modifiers=Qt.KeyboardModifier.ControlModifier)
    assert window.controller.session.position == 0


def test_menu_pauses_blurs_and_blocks_typing(qapp) -> None:
    window, clock = _window(qapp)
    _char(window, window.controller.session.current_target)
    clock.now = 10.0
    _key(window, Qt.Key.Key_F4)
    assert window.menu_open and not window.menu.isHidden() and not window.backdrop.isHidden()
    assert window.menu.x() < 40 and window.menu.y() < 80
    clock.now = 200.0
    position = window.controller.session.position
    _char(window, window.controller.session.current_target)
    assert window.controller.session.position == position
    assert window.controller.status().remaining == 50.0
    _key(window, Qt.Key.Key_Escape)
    assert not window.menu_open and window.menu.isHidden() and window.isVisible()


def test_menu_choices_drive_the_screen(qapp) -> None:
    window, _ = _window(qapp)
    _key(window, Qt.Key.Key_F4)
    window.menu.buttons[("screen", "zhuyin")].click()
    assert window.controller.content_id == "zhuyin"
    assert window.canvas._effective_label_mode() == "zhuyin"
    window.menu.buttons[("labels", "both")].click()
    assert window.canvas.label_mode == "both"
    window.menu.buttons[("dark", True)].click()
    assert window.canvas.theme == "dark" and window.menu_open
    window.menu.buttons[("screen", "shortcuts")].click()
    assert window.stack.currentIndex() == 1
    window.menu.buttons[("screen", "english")].click()
    assert window.stack.currentIndex() == 0


def test_function_keys_cycle_settings_and_update_the_menu(qapp) -> None:
    window, _ = _window(qapp)
    _key(window, Qt.Key.Key_F1)
    assert window.controller.hands == "auto" and window.menu.buttons[("hands", "auto")].isChecked()
    _key(window, Qt.Key.Key_F2)
    assert window.controller.labels == "english"
    _key(window, Qt.Key.Key_F3)
    assert window.controller.dark is True and window.canvas.theme == "dark"


def test_round_end_shows_the_card_and_enter_starts_again(qapp) -> None:
    window, clock = _window(qapp)
    _char(window, window.controller.session.current_target)
    clock.now = HARD_STOP_SECONDS + 1
    window._tick()
    assert not window.summary_card.isHidden()
    assert window.summary_card.compare_label.text() == "第一回合，之後會顯示進步幅度"
    position = window.controller.session.position
    _char(window, window.controller.session.current_target)
    assert window.controller.session.position == position      # typing is blocked
    _key(window, Qt.Key.Key_Return)
    assert window.summary_card.isHidden() and window.controller.status().remaining == 60.0
    assert window.status_label.text().startswith("01:00")


def test_progress_and_settings_come_back_after_restart(qapp, tmp_path) -> None:
    window, clock = _window(qapp, tmp_path)
    _key(window, Qt.Key.Key_F3)
    _char(window, window.controller.session.current_target)
    clock.now = HARD_STOP_SECONDS + 1
    window._tick()
    window.close()
    again, _ = _window(qapp, tmp_path)
    assert again.controller.dark is True and again.canvas.theme == "dark"
    assert len(again.controller.history()) == 1


def test_recovered_profile_is_announced_once(qapp, tmp_path) -> None:
    (tmp_path / "profile.json").write_text("{broken", encoding="utf-8")
    window, _ = _window(qapp, tmp_path)
    assert "無法讀取" in window.hint_label.text()
    _char(window, window.controller.session.current_target)
    assert window.hint_label.text() == ""


def test_unsavable_profile_is_mentioned_on_the_card(qapp, tmp_path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    clock = Clock()
    window = TypeFasterWindow(blocker / "profile.json", clock=clock)
    window.show()
    _char(window, window.controller.session.current_target)
    clock.now = HARD_STOP_SECONDS + 1
    window._tick()
    assert "無法存檔" in window.summary_card.notice_label.text()


def test_shortcut_screen_lights_the_keys_of_the_chord(qapp) -> None:
    window, _ = _window(qapp)
    _key(window, Qt.Key.Key_F4)
    window.menu.buttons[("screen", "shortcuts")].click()
    _key(window, Qt.Key.Key_F4)
    assert window.shortcut_canvas._lit == ("left_ctrl", "f")
    _key(window, Qt.Key.Key_F, modifiers=Qt.KeyboardModifier.ControlModifier)
    assert window.shortcut_canvas._lit == ("left_ctrl", "p")


def test_both_shifts_held_counts_as_the_wrong_shift(qapp) -> None:
    from typefaster.core.adaptive.corpus import Group
    from typefaster.core.adaptive.generator import Prompt

    window, _ = _window(qapp)
    session = window.controller.session
    session.prompt, session.position = Prompt("word", ("A",), (Group("A", 0, 1),)), 0
    window._held_shifts = {"left_shift", "right_shift"}
    _char(window, "A")
    assert "Shift" in window.hint_label.text()
    window._held_shifts = {"right_shift"}
    _char(window, "A")
    assert window.hint_label.text() == ""
