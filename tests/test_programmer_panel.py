from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

from typefaster.core.programmer_training import (
    ProgrammerCurriculum,
    ProgrammerTrainingSession,
    TrainingExercise,
    TrainingLesson,
)
from typefaster.gui.programmer_panel import ProgrammerTrainingPanel


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def _two_lesson_session() -> ProgrammerTrainingSession:
    return ProgrammerTrainingSession(
        ProgrammerCurriculum(
            lessons=(
                TrainingLesson(
                    id="home_row",
                    title="主鍵列",
                    goal="先求準確。",
                    exercises=(TrainingExercise("asdf jkl;", "保持手指在主鍵列。"),),
                ),
                TrainingLesson(
                    id="chords",
                    title="快捷鍵",
                    goal="少用滑鼠。",
                    exercises=(
                        TrainingExercise("Ctrl+F", "尋找文字。", input_kind="shortcut"),
                    ),
                ),
            )
        )
    )


def test_programmer_panel_selects_lessons_and_renders_progress() -> None:
    _app()
    panel = ProgrammerTrainingPanel(session=_two_lesson_session())

    assert panel.lesson_selector.count() == 2
    assert not panel.lesson_selector.isHidden()
    assert panel.lesson_selector.currentData() == "home_row"
    assert panel.target_label.text() == "asdf jkl;"
    assert "97%" in panel.goal_label.text()

    wrong = panel.submit_text("x")
    assert wrong.correct is False
    assert "0.0%" in panel.stats_label.text()
    assert "放慢" in panel.coaching_label.text()

    correct = panel.submit_text("a")
    assert correct.correct is True
    assert panel.progress_label.text().startswith("a")

    panel.select_lesson("chords")
    assert panel.lesson_selector.currentData() == "chords"
    assert panel.target_label.text() == "Ctrl+F"


def test_single_lesson_hides_the_selector() -> None:
    _app()
    panel = ProgrammerTrainingPanel()
    assert panel.lesson_selector.isHidden()
    assert panel.lesson_caption.isHidden()
    assert not panel.restart_button.isHidden()


def test_programmer_panel_captures_editor_shortcuts_without_running_them() -> None:
    app = _app()
    panel = ProgrammerTrainingPanel()
    event = QKeyEvent(
        QEvent.Type.KeyPress,
        Qt.Key.Key_F,
        Qt.KeyboardModifier.ControlModifier,
    )

    app.sendEvent(panel, event)

    assert panel.snapshot.expected_input == "Ctrl+P"
    assert panel.snapshot.correct_count == 1


def test_unnamed_wrong_keys_count_as_mistakes_but_bare_modifiers_do_not() -> None:
    app = _app()
    panel = ProgrammerTrainingPanel()
    for key in (Qt.Key.Key_End, Qt.Key.Key_Home):
        app.sendEvent(
            panel, QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier)
        )
    assert panel.snapshot.total_count == 2 and panel.snapshot.correct_count == 0
    app.sendEvent(
        panel,
        QKeyEvent(
            QEvent.Type.KeyPress, Qt.Key.Key_Control, Qt.KeyboardModifier.ControlModifier
        ),
    )
    assert panel.snapshot.total_count == 2
