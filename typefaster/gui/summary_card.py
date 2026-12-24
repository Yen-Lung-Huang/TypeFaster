"""The card shown over the practice area when a round ends."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from typefaster.core.adaptive import RoundSummary
from typefaster.core.layout import get_key_specs
from typefaster.gui.practice import sid_label

HEAT_GOOD = 0.95
HEAT_BAD = 0.70


def trend(rounds: list[dict], limit: int = 20) -> list[float]:
    """Speeds of the last ``limit`` rounds, oldest first."""

    return [float(entry.get("speed", 0.0)) for entry in rounds[-limit:]]


def comparison(rounds: list[dict]) -> tuple[float | None, float | None]:
    """The latest round against the one before it and against the earlier best."""

    speeds = trend(rounds, limit=len(rounds))
    if len(speeds) < 2:
        return None, None
    latest = speeds[-1]
    return latest - speeds[-2], latest - max(speeds[:-1])


def heat_color(accuracy: float | None, theme: dict) -> QColor:
    if accuracy is None:
        return QColor(theme["key"])
    good, bad = QColor(theme["correct"]), QColor(theme["wrong"])
    share = (accuracy - HEAT_BAD) / (HEAT_GOOD - HEAT_BAD)
    share = max(0.0, min(1.0, share))
    return QColor(
        round(bad.red() + (good.red() - bad.red()) * share),
        round(bad.green() + (good.green() - bad.green()) * share),
        round(bad.blue() + (good.blue() - bad.blue()) * share),
    )


class _Trend(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.values: list[float] = []
        self.color = QColor("#2f80ff")
        self.setFixedHeight(64)

    def paintEvent(self, event) -> None:
        del event
        if len(self.values) < 2:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        low, high = min(self.values), max(self.values)
        span = (high - low) or 1.0
        pad = 8.0
        width, height = self.width() - 2 * pad, self.height() - 2 * pad
        step = width / (len(self.values) - 1)
        points = [
            QPointF(pad + index * step, pad + height * (1.0 - (value - low) / span))
            for index, value in enumerate(self.values)
        ]
        painter.setPen(
            QPen(
                self.color,
                2.2,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        painter.drawPolyline(QPolygonF(points))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.color)
        painter.drawEllipse(points[-1], 4.5, 4.5)


class _Heat(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.accuracy: dict[str, float] = {}
        self.theme: dict | None = None
        self.setFixedHeight(128)

    def paintEvent(self, event) -> None:
        del event
        if self.theme is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        specs = get_key_specs()
        rows = max(spec.row for spec in specs) + 1
        widths = {
            row: max(s.x + s.width for s in specs if s.row == row)
            for row in range(rows)
        }
        units = max(widths.values())
        unit = min(self.width() / units, self.height() / rows)
        left = (self.width() - units * unit) / 2.0
        top = (self.height() - rows * unit) / 2.0
        gap = unit * 0.12
        painter.setPen(QPen(QColor(self.theme["key_border"]), 1.0))
        for spec in specs:
            x = left + ((units - widths[spec.row]) / 2.0 + spec.x) * unit
            rect = QRectF(
                x, top + spec.row * unit, spec.width * unit - gap, unit - gap
            )
            painter.setBrush(heat_color(self.accuracy.get(spec.id), self.theme))
            painter.drawRoundedRect(rect, unit * 0.18, unit * 0.18)


class SummaryCard(QWidget):
    """Covers its parent; call ``show_summary`` when a round ends."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._veil = QColor("#f4f6fb")
        self.card = QFrame(self)
        self.card.setObjectName("summaryCard")
        self.card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(32, 26, 32, 24)
        layout.setSpacing(8)

        self.speed_label = self._label("summarySpeed")
        self.accuracy_label = self._label("summaryAccuracy")
        self.compare_label = self._label("summaryText")
        self.trend_view = _Trend()
        self.heat_view = _Heat()
        self.weakest_label = self._label("summaryText")
        self.unlocked_label = self._label("summaryUnlocked")
        self.notice_label = self._label("summaryNotice")
        self.notice_label.setWordWrap(True)
        self.hint_label = self._label("summaryHint")
        self.hint_label.setText("按 Enter 開始下一回合")
        for widget in (
            self.speed_label,
            self.accuracy_label,
            self.compare_label,
            self.trend_view,
            self.heat_view,
            self.weakest_label,
            self.unlocked_label,
            self.notice_label,
            self.hint_label,
        ):
            layout.addWidget(widget)
        self.hide()

    def show_summary(
        self,
        summary: RoundSummary,
        rounds: list[dict],
        key_accuracy: dict[str, float],
        theme: dict,
        notice: str = "",
    ) -> None:
        unit = "鍵/分" if summary.speed_unit == "kpm" else "WPM"
        self.speed_label.setText(f"{summary.speed:.0f} {unit}")
        self.accuracy_label.setText(f"正確率 {summary.accuracy * 100:.0f}%")

        previous, best = comparison(rounds)
        if summary.placement:
            self.compare_label.setText("程度檢測完成")
        elif previous is None or best is None:
            self.compare_label.setText("第一回合，之後會顯示進步幅度")
        else:
            record = "個人最佳" if best >= 0 else f"距個人最佳 {best:+.0f}"
            self.compare_label.setText(f"比上一回合 {previous:+.0f}　{record}")

        if summary.slow:
            names = "、".join(sid_label(s) for s in summary.slow)
            self.weakest_label.setText(
                f"需加快：{names}（平均每鍵 {summary.target_ms:g} 毫秒內）"
            )
        elif summary.weakest:
            names = "、".join(sid_label(sid) for sid in summary.weakest)
            self.weakest_label.setText(f"還弱的鍵：{names}")
        elif summary.learning:
            names = "、".join(sid_label(s) for s in summary.learning)
            self.weakest_label.setText(f"還需累積練習：{names}")
        else:
            self.weakest_label.setText("沒有特別弱的鍵")
        self.unlocked_label.setVisible(
            bool(summary.unlocked) or summary.placement or summary.leveled_up
        )
        if summary.placement:
            self.unlocked_label.setText(
                f"直接開放 {len(summary.unlocked)} 個鍵"
                if summary.unlocked
                else "這次沒有開放新鍵，從目前的進度繼續練"
            )
        elif summary.leveled_up:
            self.unlocked_label.setText(
                f"全部達標！新目標：平均每鍵 {summary.target_ms:g} 毫秒內"
            )
        elif summary.unlocked:
            names = "、".join(sid_label(sid) for sid in summary.unlocked)
            self.unlocked_label.setText(f"解鎖新鍵：{names}")
        self.notice_label.setVisible(bool(notice))
        self.notice_label.setText(notice)

        self.trend_view.values = trend(rounds)
        self.trend_view.color = QColor(theme["accent"])
        self.trend_view.setVisible(len(self.trend_view.values) >= 2)
        self.heat_view.accuracy = dict(key_accuracy)
        self.heat_view.theme = theme
        self.apply_theme(theme)
        self._place()
        self.show()
        self.raise_()

    def apply_theme(self, theme: dict) -> None:
        self._veil = QColor(theme["window_bg"])
        self.heat_view.theme = theme
        self.trend_view.color = QColor(theme["accent"])
        self.setStyleSheet(
            f"""
            #summaryCard {{
                background: {theme["board"]};
                border: 1px solid {theme["key_border"]};
                border-radius: 18px;
            }}
            #summaryCard QLabel, #summaryCard QWidget {{ background: transparent; }}
            #summarySpeed {{ font-size: 44px; font-weight: 800; color: {theme["title"]}; }}
            #summaryAccuracy {{ font-size: 18px; font-weight: 600; color: {theme["text"]}; }}
            #summaryText {{ font-size: 14px; color: {theme["text"]}; }}
            #summaryUnlocked {{ font-size: 14px; font-weight: 700; color: {theme["correct"]}; }}
            #summaryNotice {{ font-size: 12px; color: {theme["wrong"]}; }}
            #summaryHint {{ font-size: 12px; color: {theme["muted"]}; padding-top: 6px; }}
            """
        )
        self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._place(resize_self=False)

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        veil = QColor(self._veil)
        veil.setAlphaF(0.7)
        painter.fillRect(self.rect(), veil)

    def _place(self, resize_self: bool = True) -> None:
        parent = self.parentWidget()
        if parent is not None and resize_self:
            self.setGeometry(parent.rect())
        width = int(max(520, min(760, self.width() * 0.6)))
        self.card.setFixedWidth(width)
        self.card.adjustSize()
        self.card.move(
            (self.width() - width) // 2,
            max(8, (self.height() - self.card.height()) // 2),
        )

    def _label(self, name: str) -> QLabel:
        label = QLabel()
        label.setObjectName(name)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        return label


__all__ = ["SummaryCard", "comparison", "heat_color", "trend"]
