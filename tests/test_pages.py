from __future__ import annotations

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

from typefaster.core.adaptive.session import HARD_STOP_SECONDS
from typefaster.gui.app import TypeFasterWindow, check


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


def _window(tmp_path=None):
    clock = Clock()
    window = TypeFasterWindow(tmp_path / "p.json" if tmp_path else None, clock=clock)
    window.resize(1280, 800)
    window.show()
    QApplication.processEvents()
    return window, clock


def _key(window, key, text="", modifiers=Qt.KeyboardModifier.NoModifier) -> None:
    event = QKeyEvent(QEvent.Type.KeyPress, key, modifiers, text)
    QApplication.sendEvent(window, event)


def _type(window, clock, gap: float, until) -> None:
    session = window.controller.session
    for _ in range(3000):
        if until(session):
            return
        clock.now += gap
        shift = session.current_guide.shift_key_id
        window._held_shifts = {shift} if shift else set()
        _key(window, Qt.Key.Key_unknown, session.current_target)
    raise AssertionError("never finished")


def test_placement_is_offered_run_and_saved(qapp, tmp_path) -> None:
    window, clock = _window(tmp_path)
    assert "F5" in window.hint_label.text()
    _key(window, Qt.Key.Key_F5)
    assert window.controller.placing and "Esc" in window.hint_label.text()
    _type(window, clock, 0.25, lambda s: s.summary is not None)
    assert "程度檢測完成" in window.summary_card.compare_label.text()
    assert "直接開放 40 個鍵" == window.summary_card.unlocked_label.text()
    _key(window, Qt.Key.Key_Return)
    assert not window.controller.placing and window.summary_card.isHidden()
    assert window.controller.status().remaining == 60.0
    assert window.controller.history() == []  # not an ordinary round
    again, _ = _window(tmp_path)
    assert again.controller.profile.progress["english"].complete
    assert again.hint_label.text() == ""


def test_escape_cancels_the_test_but_not_the_program(qapp) -> None:
    window, _ = _window()
    _key(window, Qt.Key.Key_F5)
    _key(window, Qt.Key.Key_Escape)
    assert not window.controller.placing and window.isVisible()
    _key(window, Qt.Key.Key_F5)
    _key(window, Qt.Key.Key_F4)
    window.menu.buttons[("screen", "zhuyin")].click()
    assert not window.controller.placing


def test_progress_page_pauses_the_round_and_comes_back(qapp) -> None:
    window, clock = _window()
    _key(window, Qt.Key.Key_unknown, window.controller.session.current_target)
    clock.now = 10.0
    _key(window, Qt.Key.Key_F6)
    assert window.stack.currentWidget() is window.progress_page
    clock.now = 500.0
    window._tick()
    position = window.controller.session.position
    _key(window, Qt.Key.Key_unknown, window.controller.session.current_target)
    assert window.controller.session.position == position
    for button in window.progress_page.tabs.values():
        button.click()
        assert not window.grab().isNull()
    _key(window, Qt.Key.Key_F4)  # the menu must not restart the clock
    _key(window, Qt.Key.Key_F4)
    clock.now = 900.0
    assert window.controller.status().remaining == 50.0
    _key(window, Qt.Key.Key_Escape)
    assert window.stack.currentIndex() == 0 and window.isVisible()
    clock.now = 905.0
    assert window.controller.status().remaining == 45.0


def test_custom_text_from_menu_to_practice_and_back(qapp, tmp_path) -> None:
    window, clock = _window(tmp_path)
    _key(window, Qt.Key.Key_F4)
    window.menu.buttons[("screen", "custom")].click()
    page = window.text_page
    assert window.stack.currentWidget() is page and not window.menu_open
    assert not page.start_button.isEnabled()
    page.editor.setPlainText("print('hi')\n中文\nsecond line")
    assert page.count_label.text() == "可練習 2 行，略過 1 行"
    page.start_button.click()
    assert window.controller.screen == "custom" and window.stack.currentIndex() == 0
    assert "".join(window.controller.session.prompt.targets) == "print('hi')"
    _type(window, clock, 0.1, lambda s: s.line == 1)
    clock.now += HARD_STOP_SECONDS
    window._tick()
    assert not window.summary_card.isHidden()
    window.close()
    again, _ = _window(tmp_path)
    assert again.controller.screen == "custom"
    assert "".join(again.controller.session.prompt.targets) == "second line"


def test_cancelling_the_editor_changes_nothing(qapp) -> None:
    window, _ = _window()
    window.menu.triggered.emit("edit_text")
    window.text_page.editor.setPlainText("abc")
    QApplication.sendEvent(
        window,
        QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier),
    )
    assert window.controller.screen == "english" and window.controller.custom_text == ""
    assert window.isVisible() and window.stack.currentIndex() == 0


def test_a_finished_drill_is_saved_and_enter_starts_another(qapp, tmp_path) -> None:
    window, clock = _window(tmp_path)
    window.controller.set_screen("shortcuts")
    window._show_screen()
    panel = window.programmer_panel
    while not panel.snapshot.lesson_completed:
        clock.now += 1.0
        target = panel.snapshot.expected_input
        *names, last = target.split("+")
        modifiers = Qt.KeyboardModifier.NoModifier
        for name in names:
            modifiers |= {
                "Ctrl": Qt.KeyboardModifier.ControlModifier,
                "Alt": Qt.KeyboardModifier.AltModifier,
                "Shift": Qt.KeyboardModifier.ShiftModifier,
            }[name]
        key = {"/": Qt.Key.Key_Slash}.get(last) or getattr(Qt.Key, f"Key_{last}")
        _key(window, key, modifiers=modifiers)
    report = window.controller.report("shortcuts")
    assert report.rounds == 1 and report.best == 60.0 and report.opened == 10
    _key(window, Qt.Key.Key_Return)
    assert not panel.snapshot.lesson_completed and panel.snapshot.total_count == 0
    assert window.controller.report("shortcuts").rounds == 1


def test_installed_copy_check_passes(qapp) -> None:
    assert check() == 0
