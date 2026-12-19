"""The line of text being typed: done, current and upcoming characters."""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QElapsedTimer, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter
from PySide6.QtWidgets import QSizePolicy, QWidget

from typefaster.core.adaptive.generator import Prompt

FIRST_TONE = "ˉ"
ERROR_MS = 180
_MAX_FONT_PX = 58.0  # 44pt
_SCROLL_RATE = 16.0  # how quickly the line catches up with the cursor (1/s)
_EDGE = 12.0


@dataclass(frozen=True)
class Cell:
    text: str
    ruby: tuple[str, ...]
    ruby_done: int
    state: str  # "done" | "current" | "todo"


def build_cells(prompt: Prompt, position: int) -> list[Cell]:
    """One cell per key, or per character when it is typed as several keys."""

    cells: list[Cell] = []
    for group in prompt.groups:
        targets = prompt.targets[group.start : group.start + group.length]
        end = group.start + group.length
        joined = "".join(targets)
        if group.label in (joined, joined.rstrip(" ")):
            for offset, target in enumerate(targets):
                index = group.start + offset
                cells.append(Cell(target, (), 0, _state(index, index + 1, position)))
            continue
        ruby = tuple(FIRST_TONE if target == " " else target for target in targets)
        done = max(0, min(group.length, position - group.start))
        cells.append(Cell(group.label, ruby, done, _state(group.start, end, position)))
    return cells


def _state(start: int, end: int, position: int) -> str:
    if position >= end:
        return "done"
    return "current" if position >= start else "todo"


class TextLine(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.cells: list[Cell] = []
        self.error_active = False
        self._colors = {
            "text": QColor("#1a2233"),
            "muted": QColor("#7a8599"),
            "accent": QColor("#2f80ff"),
            "wrong": QColor("#ef4444"),
        }
        self._prompt: Prompt | None = None
        self._boxes: list[tuple[float, float]] = []  # x, width per cell
        self._total = 0.0
        self._scroll = 0.0  # where the line is drawn now
        self._scroll_to = 0.0
        self._clock = QElapsedTimer()
        self._error_clock = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._animate)
        self._error_timer = QTimer(self)
        self._error_timer.setSingleShot(True)
        self._error_timer.timeout.connect(self.clear_error)
        self.setFixedHeight(96)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    # -- public -----------------------------------------------------------

    def set_prompt(self, prompt: Prompt, position: int) -> None:
        fresh = prompt is not self._prompt
        self._prompt = prompt
        self.cells = build_cells(prompt, position)
        self._measure()
        if fresh or not self.isVisible():
            self._scroll = self._scroll_to
        elif abs(self._scroll - self._scroll_to) > 0.5:
            self._clock.start()
            self._timer.start()
        self.update()

    def set_colors(
        self, text: QColor, muted: QColor, accent: QColor, wrong: QColor
    ) -> None:
        self._colors = {
            "text": QColor(text),
            "muted": QColor(muted),
            "accent": QColor(accent),
            "wrong": QColor(wrong),
        }
        self.update()

    def flash_error(self) -> None:
        self.error_active = True
        self._error_clock.start()
        self._error_timer.start(ERROR_MS)
        self._clock.start()
        self._timer.start()
        self.update()

    def clear_error(self) -> None:
        self.error_active = False
        self._error_timer.stop()
        self.update()

    def current_cell_rect(self) -> QRectF:
        """Where the current cell rests once the line has finished scrolling."""

        for cell, (x, width) in zip(self.cells, self._boxes, strict=True):
            if cell.state == "current":
                return QRectF(self._scroll_to + x, 0.0, width, float(self.height()))
        return QRectF(self._scroll_to + self._total, 0.0, 0.0, float(self.height()))

    # -- layout -----------------------------------------------------------

    def _has_ruby(self) -> bool:
        return any(cell.ruby for cell in self.cells)

    def _fonts(self) -> tuple[QFont, QFont]:
        share = 0.30 if self._has_ruby() else 0.38
        size = max(12.0, min(self.height() * share, _MAX_FONT_PX))
        main = QFont(self.font())
        main.setPixelSize(round(size))
        main.setWeight(QFont.Weight.DemiBold)
        ruby = QFont(self.font())
        ruby.setPixelSize(max(9, round(size * 0.45)))
        return main, ruby

    def _measure(self) -> None:
        main, ruby = self._fonts()
        main_metrics, ruby_metrics = QFontMetricsF(main), QFontMetricsF(ruby)
        space = main_metrics.horizontalAdvance("n") * 0.75
        # Characters with a reading above them all get the same width, so the
        # line keeps an even rhythm whatever the length of each reading.
        ruby_width = max(
            (
                max(
                    main_metrics.horizontalAdvance(cell.text),
                    sum(ruby_metrics.horizontalAdvance(s) for s in cell.ruby),
                )
                for cell in self.cells
                if cell.ruby
            ),
            default=0.0,
        ) + main.pixelSize() * 0.22
        x = 0.0
        self._boxes = []
        for cell in self.cells:
            if cell.ruby:
                width = ruby_width
            elif cell.text == " ":
                width = space
            else:
                width = main_metrics.horizontalAdvance(cell.text)
            self._boxes.append((x, width))
            x += width
        self._total = x

        width = float(self.width())
        if self._total <= width - 2 * _EDGE:
            self._scroll_to = (width - self._total) / 2.0
            return
        current = next(
            (
                box
                for cell, box in zip(self.cells, self._boxes, strict=True)
                if cell.state == "current"
            ),
            (self._total, 0.0),
        )
        centre = current[0] + current[1] / 2.0
        offset = min(width * 0.4 - centre, _EDGE)
        # Never push the cursor's own cell out of sight in a tiny widget.
        offset = min(offset, width - current[0] - current[1])
        offset = max(offset, -current[0])
        self._scroll_to = offset

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.cells:
            self._measure()
            self._scroll = self._scroll_to

    # -- animation --------------------------------------------------------

    def _animate(self) -> None:
        dt = min(0.05, self._clock.restart() / 1000.0)
        gap = self._scroll_to - self._scroll
        self._scroll += gap * (1.0 - math.exp(-_SCROLL_RATE * dt))
        if abs(self._scroll_to - self._scroll) < 0.4:
            self._scroll = self._scroll_to
            if not self.error_active:
                self._timer.stop()
        self.update()

    def _shake(self) -> float:
        if not self.error_active:
            return 0.0
        progress = min(1.0, self._error_clock.elapsed() / ERROR_MS)
        return math.sin(progress * math.pi * 4) * 5.0 * (1.0 - progress)

    # -- painting ---------------------------------------------------------

    def paintEvent(self, event) -> None:
        del event
        if not self.cells:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        main, ruby = self._fonts()
        main_metrics, ruby_metrics = QFontMetricsF(main), QFontMetricsF(ruby)
        has_ruby = self._has_ruby()
        ruby_height = ruby_metrics.height() if has_ruby else 0.0
        block = ruby_height + main_metrics.height()
        top = (self.height() - block) / 2.0
        main_top = top + ruby_height
        baseline_gap = max(2.0, main.pixelSize() * 0.08)
        shake = self._shake()
        active = self._colors["wrong" if self.error_active else "accent"]

        for cell, (x, width) in zip(self.cells, self._boxes, strict=True):
            left = self._scroll + x
            if left > self.width() or left + width < 0:
                continue
            current = cell.state == "current"
            if current:
                left += shake
            color = (
                active
                if current
                else self._colors["muted" if cell.state == "done" else "text"]
            )
            rect = QRectF(left, main_top, width, main_metrics.height())
            painter.setFont(main)
            painter.setPen(color)
            if cell.text != " ":
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, cell.text)
            if current:
                inset = width * 0.12
                line = QRectF(
                    left + inset,
                    rect.bottom() + baseline_gap,
                    width - 2 * inset,
                    max(2.0, main.pixelSize() * 0.07),
                )
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(active)
                painter.drawRoundedRect(line, 1.5, 1.5)
            if cell.ruby:
                self._draw_ruby(painter, cell, left, top, width, ruby, ruby_metrics)
        painter.end()

    def _draw_ruby(
        self,
        painter: QPainter,
        cell: Cell,
        left: float,
        top: float,
        width: float,
        font: QFont,
        metrics: QFontMetricsF,
    ) -> None:
        painter.setFont(font)
        total = sum(metrics.horizontalAdvance(symbol) for symbol in cell.ruby)
        x = left + (width - total) / 2.0
        for index, symbol in enumerate(cell.ruby):
            advance = metrics.horizontalAdvance(symbol)
            if cell.state == "done" or index < cell.ruby_done:
                color = self._colors["muted"]
            elif cell.state == "current" and index == cell.ruby_done:
                color = self._colors["wrong" if self.error_active else "accent"]
            else:
                color = self._colors["text"]
            painter.setPen(color)
            painter.drawText(
                QRectF(x, top, advance, metrics.height()),
                Qt.AlignmentFlag.AlignCenter,
                symbol,
            )
            x += advance


__all__ = ["Cell", "TextLine", "build_cells"]
