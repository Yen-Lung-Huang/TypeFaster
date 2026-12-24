from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent, QKeySequence
from PySide6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from typefaster.core.programmer_training import (
    ProgrammerTrainingSession,
    TrainingAttempt,
    TrainingSnapshot,
)

_MODIFIER_KEYS = frozenset(
    {
        Qt.Key.Key_Shift,
        Qt.Key.Key_Control,
        Qt.Key.Key_Alt,
        Qt.Key.Key_Meta,
        Qt.Key.Key_AltGr,
        Qt.Key.Key_CapsLock,
    }
)
_UNNAMED_KEY = "F24"  # stands in for keys the drill cannot name; never a target


class ProgrammerTrainingPanel(QWidget):
    """Render the programmer curriculum and adapt Qt key events to its seam."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        session: ProgrammerTrainingSession | None = None,
    ) -> None:
        super().__init__(parent)
        self.session = session or ProgrammerTrainingSession()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.lesson_selector = QComboBox()
        for lesson in self.session.curriculum.lessons:
            self.lesson_selector.addItem(lesson.title, lesson.id)
        self.lesson_selector.currentIndexChanged.connect(self._lesson_changed)
        self.lesson_caption = QLabel("課程")
        if self.lesson_selector.count() == 1:
            self.lesson_selector.hide()
            self.lesson_caption.hide()

        self.restart_button = QPushButton("重新開始")
        self.restart_button.clicked.connect(self.restart)
        self.goal_label = QLabel()
        self.goal_label.setWordWrap(True)
        self.target_label = QLabel()
        self.target_label.setObjectName("trainingTarget")
        self.target_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.progress_label = QLabel()
        self.progress_label.setObjectName("trainingProgress")
        self.progress_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.instruction_label = QLabel()
        self.instruction_label.setWordWrap(True)
        self.stats_label = QLabel()
        self.coaching_label = QLabel()
        self.coaching_label.setWordWrap(True)
        self.coaching_label.setObjectName("trainingCoaching")

        self._build_layout()
        self._sync_view()

    @property
    def snapshot(self) -> TrainingSnapshot:
        return self.session.snapshot()

    def select_lesson(self, lesson_id: str) -> TrainingSnapshot:
        index = self.lesson_selector.findData(lesson_id)
        if index < 0:
            self.session.curriculum.lesson(lesson_id)
        self.lesson_selector.blockSignals(True)
        self.lesson_selector.setCurrentIndex(index)
        self.lesson_selector.blockSignals(False)
        snapshot = self.session.select_lesson(lesson_id)
        self._sync_view(snapshot)
        self.setFocus()
        return snapshot

    def restart(self) -> TrainingSnapshot:
        snapshot = self.session.restart()
        self._sync_view(snapshot)
        self.setFocus()
        return snapshot

    def submit_text(self, text: str) -> TrainingAttempt:
        if self.snapshot.input_kind != "text":
            raise ValueError("the current exercise expects an editor shortcut")
        attempt = self.session.attempt(text)
        self._sync_view(attempt.snapshot, attempt)
        return attempt

    def submit_shortcut(self, shortcut: str) -> TrainingAttempt:
        if self.snapshot.input_kind != "shortcut":
            raise ValueError("the current exercise expects typed text")
        attempt = self.session.attempt(shortcut)
        self._sync_view(attempt.snapshot, attempt)
        return attempt

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if self.snapshot.lesson_completed:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.restart()
                event.accept()
                return
            super().keyPressEvent(event)
            return
        if self.snapshot.input_kind == "shortcut":
            shortcut = QKeySequence(event.keyCombination()).toString(
                QKeySequence.SequenceFormat.PortableText
            )
            if shortcut:
                try:
                    self.submit_shortcut(shortcut)
                except ValueError:
                    if event.key() in _MODIFIER_KEYS:
                        super().keyPressEvent(event)
                        return
                    # A key the drill has no name for is still a wrong answer.
                    self.submit_shortcut(_UNNAMED_KEY)
                event.accept()
                return
        text = event.text()
        if len(text) == 1 and not event.modifiers() & (
            Qt.KeyboardModifier.ControlModifier
            | Qt.KeyboardModifier.AltModifier
            | Qt.KeyboardModifier.MetaModifier
        ):
            self.submit_text(text)
            event.accept()
            return
        super().keyPressEvent(event)

    def _lesson_changed(self, index: int) -> None:
        lesson_id = self.lesson_selector.itemData(index)
        if lesson_id:
            self.session.select_lesson(str(lesson_id))
            self._sync_view()
            self.setFocus()

    def _build_layout(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 28)
        root.setSpacing(16)

        heading = QHBoxLayout()
        heading.addWidget(self.lesson_caption)
        heading.addWidget(self.lesson_selector, 1)
        if self.lesson_selector.isHidden():
            heading.addStretch(1)
        heading.addWidget(self.restart_button)
        root.addLayout(heading)
        root.addWidget(self.goal_label)

        details = QGridLayout()
        details.setHorizontalSpacing(20)
        details.setVerticalSpacing(10)
        details.addWidget(QLabel("本題"), 0, 0)
        details.addWidget(QLabel("你的進度"), 0, 1)
        details.addWidget(QLabel("準確率"), 0, 2)
        details.addWidget(self.target_label, 1, 0)
        details.addWidget(self.progress_label, 1, 1)
        details.addWidget(self.stats_label, 1, 2)
        details.setColumnStretch(0, 2)
        details.setColumnStretch(1, 2)
        details.setColumnStretch(2, 1)
        root.addLayout(details)
        root.addWidget(self.instruction_label)
        root.addStretch(1)
        root.addWidget(self.coaching_label)

    def _sync_view(
        self,
        snapshot: TrainingSnapshot | None = None,
        attempt: TrainingAttempt | None = None,
    ) -> None:
        state = snapshot or self.snapshot
        self.goal_label.setText(
            f"目標：{state.lesson_goal}　通過標準：準確率 {state.minimum_accuracy:.0f}%"
        )
        if state.lesson_completed:
            self.target_label.setText("本課完成")
            result = "達標" if state.lesson_passed else "請重練"
            self.progress_label.setText(f"{result}　按 Enter 再練一輪")
        else:
            self.target_label.setText(state.current_target)
            cursor = "▌" if state.input_kind == "text" else "按下："
            self.progress_label.setText(
                f"{state.typed_prefix}{cursor}{state.remaining}"
            )
        self.stats_label.setText(
            f"{state.accuracy:.1f}%\n{state.correct_count}/{state.total_count}\n"
            f"題目 {state.exercise_index + (0 if state.lesson_completed else 1)}/{state.exercise_count}"
        )
        self.instruction_label.setText(f"提示：{state.instruction}")
        feedback = ""
        if attempt is not None:
            feedback = (
                "正確。" if attempt.correct else f"剛才需要的是 {attempt.expected!r}。"
            )
        self.coaching_label.setText(f"{feedback} {state.coaching}".strip())


__all__ = ["ProgrammerTrainingPanel"]
