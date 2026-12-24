"""Long-term progress: speed over time, keys opened, and keys to review."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from typefaster.core.adaptive import ProgressReport
from typefaster.gui.practice import sid_label, unit_label

TABS = (
    ("english", "英文"),
    ("zhuyin", "注音"),
    ("code", "程式符號"),
    ("shortcuts", "快捷鍵"),
    ("custom", "自訂文字"),
)
_DUE_SHOWN = 12


def smoothed(values: tuple[float, ...], span: int = 7) -> list[float]:
    """The average of each value and up to ``span - 1`` before it."""

    return [
        sum(values[max(0, i - span + 1) : i + 1]) / min(i + 1, span)
        for i in range(len(values))
    ]


class SpeedChart(QWidget):
    """Every round as a dot, with a line for the running average."""

    def __init__(self) -> None:
        super().__init__()
        self.values: tuple[float, ...] = ()
        self.unit = "WPM"
        self.theme: dict = {}
        self.setMinimumHeight(150)

    def paintEvent(self, event) -> None:
        del event
        if not self.theme:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont(self.font())
        font.setPixelSize(12)
        painter.setFont(font)
        muted = QColor(self.theme["muted"])
        painter.setPen(muted)
        if len(self.values) < 2:
            painter.drawText(
                self.rect(), Qt.AlignmentFlag.AlignCenter, "完成兩回合後會顯示速度變化"
            )
            return
        high = max(10.0, -(-max(self.values) // 10) * 10.0)
        area = QRectF(self.rect()).adjusted(44, 22, -12, -24)
        for share in (0.0, 0.5, 1.0):
            y = area.bottom() - area.height() * share
            painter.setPen(QPen(QColor(self.theme["key_border"]), 1.0))
            painter.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
            painter.setPen(muted)
            painter.drawText(
                QRectF(0, y - 9, 36, 18),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"{high * share:.0f}",
            )
        painter.drawText(QRectF(8, 0, 300, 16), Qt.AlignmentFlag.AlignLeft, self.unit)
        bottom = QRectF(area.left(), area.bottom() + 5, area.width(), 18)
        painter.drawText(bottom, Qt.AlignmentFlag.AlignLeft, "較早")
        painter.drawText(bottom, Qt.AlignmentFlag.AlignRight, "最近")

        step = area.width() / (len(self.values) - 1)

        def points(values) -> list[QPointF]:
            return [
                QPointF(
                    area.left() + i * step,
                    area.bottom() - area.height() * value / high,
                )
                for i, value in enumerate(values)
            ]

        accent = QColor(self.theme["accent"])
        dot = QColor(accent)
        dot.setAlphaF(0.35)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(dot)
        for point in points(self.values):
            painter.drawEllipse(point, 2.5, 2.5)
        painter.setPen(QPen(accent, 2.2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPolyline(QPolygonF(points(smoothed(self.values))))


class KeyChips(QWidget):
    """One chip per key, in unlock order."""

    _HEIGHT = 28.0
    _GAP = 6.0

    def __init__(self) -> None:
        super().__init__()
        self.keys: tuple[tuple[str, str], ...] = ()
        self.theme: dict = {}

    def set_keys(self, keys: tuple[tuple[str, str], ...]) -> None:
        self.keys = keys
        self._fit()
        self.update()

    def _boxes(self) -> list[tuple[QRectF, str, str]]:
        metrics = QFontMetricsF(self._font())
        x = y = 0.0
        boxes = []
        for sid, state in self.keys:
            label = sid_label(sid)
            width = max(self._HEIGHT, metrics.horizontalAdvance(label) + 16)
            if x and x + width > self.width():
                x, y = 0.0, y + self._HEIGHT + self._GAP
            boxes.append((QRectF(x, y, width, self._HEIGHT), label, state))
            x += width + self._GAP
        return boxes

    def _font(self) -> QFont:
        font = QFont(self.font())
        font.setPixelSize(13)
        return font

    def _fit(self) -> None:
        boxes = self._boxes()
        height = round(boxes[-1][0].bottom()) + 2 if boxes else 0
        if height != self.minimumHeight():
            self.setFixedHeight(height)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()

    def paintEvent(self, event) -> None:
        del event
        if not self.theme:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(self._font())
        for rect, label, state in self._boxes():
            rect = rect.adjusted(0.5, 0.5, -0.5, -0.5)
            text = QColor(self.theme["text"])
            fill, border = QColor(self.theme["key"]), QColor(self.theme["key_border"])
            if state == "mastered":
                border = QColor(self.theme["correct"])
                fill = QColor(border)
                fill.setAlphaF(0.22)
            elif state == "learning":
                border = QColor(self.theme["accent"])
            else:
                text = QColor(self.theme["muted"])
                fill = QColor(Qt.GlobalColor.transparent)
            style = Qt.PenStyle.DashLine if state == "locked" else Qt.PenStyle.SolidLine
            painter.setPen(QPen(border, 1.2, style))
            painter.setBrush(fill)
            painter.drawRoundedRect(rect, 7, 7)
            painter.setPen(text)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)


class ProgressPage(QWidget):
    """Ask for a tab with ``selected``; show it with ``show_report``."""

    selected = Signal(str)
    closed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.tabs: dict[str, QPushButton] = {}
        group = QButtonGroup(self)
        head = QHBoxLayout()
        title = QLabel("進度")
        title.setObjectName("pageTitle")
        head.addWidget(title)
        head.addSpacing(16)
        for content, text in TABS:
            button = QPushButton(text)
            button.setObjectName("pageTab")
            button.setCheckable(True)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(lambda _=False, c=content: self.selected.emit(c))
            group.addButton(button)
            head.addWidget(button)
            self.tabs[content] = button
        head.addStretch(1)
        back = QPushButton("返回練習 (Esc)")
        back.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        back.clicked.connect(self.closed)
        head.addWidget(back)

        figures = QHBoxLayout()
        self.figures: dict[str, QLabel] = {}
        for name, caption in (
            ("recent", "最近 10 回合平均"),
            ("best", "最佳"),
            ("accuracy", "最近 10 回合正確率"),
            ("rounds", "回合"),
            ("minutes", "練習分鐘"),
            ("streak", "連續天數"),
        ):
            value = QLabel()
            value.setObjectName("pageFigure")
            note = QLabel(caption)
            note.setObjectName("pageNote")
            column = QVBoxLayout()
            column.setSpacing(0)
            column.addWidget(value)
            column.addWidget(note)
            figures.addLayout(column, 1)
            self.figures[name] = value

        self.chart = SpeedChart()
        self.keys_label = QLabel()
        self.keys_label.setObjectName("pageHeading")
        self.legend = QLabel("綠底：已熟練　藍框：練習中　虛線：未解鎖")
        self.legend.setObjectName("pageNote")
        self.chips = KeyChips()
        self.due_label = QLabel()
        self.due_label.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(64, 8, 64, 28)
        layout.setSpacing(14)
        layout.addLayout(head)
        layout.addLayout(figures)
        layout.addWidget(self.chart, 1)
        layout.addWidget(self.keys_label)
        layout.addWidget(self.legend)
        layout.addWidget(self.chips)
        layout.addWidget(self.due_label)

    def show_report(self, content: str, report: ProgressReport, theme: dict) -> None:
        self.tabs[content].setChecked(True)
        unit = unit_label(content)
        blank = "–"
        some = report.rounds > 0
        texts = {
            "recent": f"{report.recent:.0f} {unit}" if some else blank,
            "best": f"{report.best:.0f} {unit}" if some else blank,
            "accuracy": f"{report.accuracy * 100:.0f}%" if some else blank,
            "rounds": f"{report.rounds}",
            "minutes": f"{report.minutes:.0f}",
            "streak": f"{report.streak}",
        }
        for name, text in texts.items():
            self.figures[name].setText(text)
        self.chart.values, self.chart.unit = report.speeds, unit

        target = f"目標：平均每鍵 {report.target_ms:g} 毫秒內"
        if content in ("shortcuts", "custom"):
            self.keys_label.setText(f"練過 {report.opened} 個" if report.opened else "")
        else:
            self.keys_label.setText(f"已解鎖 {report.opened}/{report.total}　{target}")
        self.legend.setVisible(bool(report.keys))
        self.chips.set_keys(report.keys)
        names = [sid_label(sid) for sid in report.due[:_DUE_SHOWN]]
        more = len(report.due) - len(names)
        if names:
            tail = f" 等 {len(report.due)} 個" if more else ""
            self.due_label.setText(f"今天該複習：{'、'.join(names)}{tail}")
        else:
            self.due_label.setText("今天沒有到期要複習的鍵")
        self.apply_theme(theme)

    def apply_theme(self, theme: dict) -> None:
        self.chart.theme = self.chips.theme = theme
        self.chart.update()
        self.chips.update()


__all__ = ["KeyChips", "ProgressPage", "SpeedChart", "smoothed"]
