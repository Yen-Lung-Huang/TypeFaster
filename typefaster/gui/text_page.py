"""Where the player pastes the text they want to practise on."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from typefaster.core.adaptive import parse_text


class CustomTextPage(QWidget):
    accepted = Signal(str)
    cancelled = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        title = QLabel("自訂文字")
        title.setObjectName("pageTitle")
        about = QLabel(
            "貼上想練的英文或程式碼。含有中文等無法直接輸入的字元的行會略過，"
            "行首縮排不需要輸入。"
        )
        about.setObjectName("pageNote")
        about.setWordWrap(True)
        self.editor = QPlainTextEdit()
        self.editor.setTabChangesFocus(True)
        self.editor.textChanged.connect(self._sync)
        self.count_label = QLabel()
        self.count_label.setObjectName("pageNote")
        self.paste_button = QPushButton("以剪貼簿取代")
        self.paste_button.clicked.connect(self._paste)
        self.cancel_button = QPushButton("取消 (Esc)")
        self.cancel_button.clicked.connect(self.cancelled)
        self.start_button = QPushButton("開始練習")
        self.start_button.clicked.connect(
            lambda: self.accepted.emit(self.editor.toPlainText())
        )
        buttons = QHBoxLayout()
        buttons.addWidget(self.paste_button)
        buttons.addWidget(self.count_label, 1)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.start_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(64, 8, 64, 32)
        layout.setSpacing(12)
        layout.addWidget(title)
        layout.addWidget(about)
        layout.addWidget(self.editor, 1)
        layout.addLayout(buttons)
        self._sync()

    def open(self, text: str) -> None:
        self.editor.setPlainText(text)
        self._sync()
        self.editor.setFocus(Qt.FocusReason.OtherFocusReason)

    def _paste(self) -> None:
        self.editor.setPlainText(QApplication.clipboard().text())
        self.editor.setFocus(Qt.FocusReason.OtherFocusReason)

    def _sync(self) -> None:
        parsed = parse_text(self.editor.toPlainText())
        note = f"可練習 {len(parsed.lines)} 行"
        if parsed.skipped:
            note += f"，略過 {parsed.skipped} 行"
        self.count_label.setText(note)
        self.start_button.setEnabled(bool(parsed.lines))


__all__ = ["CustomTextPage"]
