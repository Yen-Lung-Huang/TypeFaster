"""The settings menu that opens from the top-left corner, and its backdrop."""

from __future__ import annotations

from PySide6.QtCore import Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

SECTIONS = (
    (
        "screen",
        "練習內容",
        (
            ("english", "英文"),
            ("zhuyin", "注音"),
            ("code", "程式符號"),
            ("custom", "自訂文字"),
            ("shortcuts", "編輯器快捷鍵"),
        ),
    ),
    (
        "labels",
        "鍵帽標籤",
        (("auto", "自動"), ("english", "英文"), ("zhuyin", "注音"), ("both", "兩者")),
    ),
    ("hands", "手的引導", (("on", "開"), ("auto", "自動淡出"), ("off", "關"))),
    ("dark", "深色模式", ((True, "開"), (False, "關"))),
)
# Things to do rather than choices to keep.
ACTIONS = (
    ("placement", "程度檢測 (F5)"),
    ("progress", "進度 (F6)"),
    ("edit_text", "編輯自訂文字"),
)
_IN_A_ROW = frozenset({"labels", "hands", "dark"})
_WIDTH = 240
FADE_MS = 160


def blurred(pixmap: QPixmap, strength: int = 10) -> QPixmap:
    """A soft, darkened copy of ``pixmap`` at the same size."""

    size = pixmap.size()
    small = pixmap.scaled(
        max(1, size.width() // strength),
        max(1, size.height() // strength),
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    result = small.scaled(
        size,
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    painter = QPainter(result)
    painter.fillRect(result.rect(), QColor(0, 0, 0, round(255 * 0.35)))
    painter.end()
    result.setDevicePixelRatio(pixmap.devicePixelRatio())
    return result


class Backdrop(QWidget):
    """A blurred picture of the window, shown behind the open menu."""

    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._picture: QPixmap | None = None
        self._opacity = 1.0
        self._fade = QVariantAnimation(self)
        self._fade.setDuration(FADE_MS)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.valueChanged.connect(self._set_opacity)
        self.hide()

    def capture(self, source: QWidget, animate: bool = False) -> None:
        self.hide()
        self._picture = blurred(source.grab())
        self.setGeometry(source.rect())
        self._fade.stop()
        self._opacity = 1.0
        if animate:
            self._opacity = 0.0
            self._fade.start()
        self.show()
        self.raise_()

    def paintEvent(self, event) -> None:
        del event
        if self._picture is None:
            return
        painter = QPainter(self)
        painter.setOpacity(self._opacity)
        painter.drawPixmap(self.rect(), self._picture)

    def mousePressEvent(self, event) -> None:
        del event
        self.clicked.emit()

    def _set_opacity(self, value) -> None:
        self._opacity = float(value)
        self.update()


class MenuPanel(QFrame):
    """Vertical list of settings; emits ``changed(kind, value)`` on a new choice."""

    changed = Signal(str, object)
    triggered = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("menuPanel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.buttons: dict[tuple[str, object], QPushButton] = {}
        self._values: dict[str, object] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(2)
        for kind, title, choices in SECTIONS:
            caption = QLabel(title)
            caption.setObjectName("menuCaption")
            if layout.count():
                layout.addSpacing(10)
            layout.addWidget(caption)
            target = layout
            if kind in _IN_A_ROW:
                target = QHBoxLayout()
                target.setSpacing(2)
                layout.addLayout(target)
            for value, text in choices:
                button = self._button(text)
                button.setCheckable(True)
                if kind in _IN_A_ROW:
                    button.setProperty("segment", True)
                else:
                    button.setFixedWidth(_WIDTH)
                button.clicked.connect(
                    lambda _checked=False, k=kind, v=value: self._choose(k, v)
                )
                target.addWidget(button)
                self.buttons[(kind, value)] = button
        layout.addSpacing(10)
        self.action_buttons: dict[str, QPushButton] = {}
        for name, text in ACTIONS:
            button = self._button(text)
            button.setFixedWidth(_WIDTH)
            button.clicked.connect(lambda _=False, n=name: self.triggered.emit(n))
            layout.addWidget(button)
            self.action_buttons[name] = button
        self.adjustSize()
        self.hide()

    @staticmethod
    def _button(text: str) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName("menuItem")
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        return button

    def set_values(self, screen: str, labels: str, hands: str, dark: bool) -> None:
        self._values = {
            "screen": screen,
            "labels": labels,
            "hands": hands,
            "dark": bool(dark),
        }
        self._sync()

    def apply_theme(self, theme: dict) -> None:
        self.setStyleSheet(
            f"""
            #menuPanel {{
                background: {theme["board"]};
                border: 1px solid {theme["key_border"]};
                border-radius: 14px;
            }}
            #menuCaption {{
                background: transparent;
                color: {theme["muted"]};
                font-size: 10px;
                font-weight: 700;
                letter-spacing: 1.2px;
                padding: 2px 8px;
            }}
            #menuItem {{
                background: transparent;
                color: {theme["text"]};
                border: 0;
                border-radius: 8px;
                padding: 7px 10px;
                text-align: left;
                font-size: 14px;
            }}
            #menuItem[segment="true"] {{
                padding: 7px 2px;
                text-align: center;
                font-size: 13px;
            }}
            #menuItem:hover:!checked {{ background: {theme["key_special"]}; }}
            #menuItem:checked {{
                background: {theme["accent"]};
                color: {theme["accent_text"]};
                font-weight: 600;
            }}
            """
        )
        self.adjustSize()

    def _choose(self, kind: str, value: object) -> None:
        if self._values.get(kind) == value:
            self._sync()  # clicking the selected row must not untick it
            return
        self._values[kind] = value
        self._sync()
        self.changed.emit(kind, value)

    def _sync(self) -> None:
        for (kind, value), button in self.buttons.items():
            button.setChecked(self._values.get(kind) == value)


__all__ = ["Backdrop", "MenuPanel", "blurred"]
