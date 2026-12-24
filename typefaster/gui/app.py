from __future__ import annotations

import math
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path

try:
    from PySide6.QtCore import (
        QEasingCurve,
        QElapsedTimer,
        QPoint,
        QPropertyAnimation,
        QRectF,
        QStandardPaths,
        Qt,
        QTimer,
    )
    from PySide6.QtGui import (
        QColor,
        QFont,
        QKeyEvent,
        QPainter,
        QPalette,
        QPen,
    )
    from PySide6.QtWidgets import (
        QApplication,
        QHBoxLayout,
        QLabel,
        QPushButton,
        QSizePolicy,
        QStackedWidget,
        QVBoxLayout,
        QWidget,
    )
except ImportError as exc:  # pragma: no cover - exercised only without GUI deps.
    raise SystemExit(
        "PySide6 is required for the GUI. Install it with: python -m pip install PySide6"
    ) from exc

from typefaster.core.adaptive import Keystroke, RoundSummary
from typefaster.core.layout import (
    KeyGuide,
    build_key_guide,
    get_extended_key_specs,
    get_key_specs,
    keys_for_shortcut,
    label_for_key,
)
from typefaster.gui.fonts import load_windows_cjk_font
from typefaster.gui.hand3d import (
    GhostStyle,
    HandPose,
    HandRig,
    build_rig,
    render_ghost,
    solve_hand,
)
from typefaster.gui.hand_motion import (
    AHEAD_WEIGHTS,
    HandMotion,
    steps_for,
    target_pose,
)
from typefaster.gui.menu_panel import Backdrop, MenuPanel
from typefaster.gui.practice import HAND_MODES, LABEL_CHOICES, PracticeController
from typefaster.gui.programmer_panel import ProgrammerTrainingPanel
from typefaster.gui.progress_page import ProgressPage
from typefaster.gui.summary_card import SummaryCard
from typefaster.gui.text_line import TextLine
from typefaster.gui.text_page import CustomTextPage

HAND_LIFT_MM = 7.0  # how high a fast-moving fingertip rises
HAND_LIFT_SPEED_MM = 150.0  # fingertip speed (mm/s) at which the lift is full
HAND_FADE_SECONDS = 0.16
# Native scan codes of the two Shift keys (Windows set 1, then X11/evdev).
SHIFT_SCAN_CODES = {
    42: "left_shift",
    54: "right_shift",
    50: "left_shift",
    62: "right_shift",
}
HAND_ROWS = 2.1  # keyboard rows of room kept below the keys for the palms
ARROW_KEYS = frozenset({"up", "down", "left", "right"})
LOOK_AHEAD = len(AHEAD_WEIGHTS)  # keys the hands are told about, current included
TICK_MS = 100
WRONG_FLASH_MS = 140
MENU_HOME = (16, 56)
MENU_SLIDE_MS = 160

THEMES = {
    "light": {
        "window_bg": "#f4f6fb",
        "title": "#0b1020",
        "text": "#1a2233",
        "muted": "#7a8599",
        "board": "#e9edf5",
        "key": "#ffffff",
        "key_special": "#f1f4fa",
        "key_border": "#dde3ee",
        "accent": "#2f80ff",
        "accent_text": "#ffffff",
        "correct": "#16a34a",
        "wrong": "#ef4444",
        "hand_fill": "#111827",
        "hand_outline": "#475569",
        "hand_glow": "#38bdf8",
        "finger_pinky": "#f43f7a",
        "finger_ring": "#f59e0b",
        "finger_middle": "#10b981",
        "finger_index": "#2f80ff",
        "finger_thumb": "#8b5cf6",
    },
    "dark": {
        "window_bg": "#0a0c11",
        "title": "#f4f7ff",
        "text": "#dfe5f2",
        "muted": "#6f7a90",
        "board": "#11141b",
        "key": "#1a1e27",
        "key_special": "#151922",
        "key_border": "#262c38",
        "accent": "#4db2ff",
        "accent_text": "#04121a",
        "correct": "#34e3a1",
        "wrong": "#ef4444",
        "hand_fill": "#020617",
        "hand_outline": "#f0f9ff",
        "hand_glow": "#38bdf8",
        "finger_pinky": "#ff5c93",
        "finger_ring": "#ffc23d",
        "finger_middle": "#34e3a1",
        "finger_index": "#4db2ff",
        "finger_thumb": "#b49bff",
    },
}


class KeyboardCanvas(QWidget):
    def __init__(self, parent: QWidget | None = None, extended: bool = False) -> None:
        """``extended`` adds the function row and arrow keys (shortcut drill)."""

        super().__init__(parent)
        self.extended = extended
        self.key_specs = get_extended_key_specs() if extended else get_key_specs()
        self._lit: tuple[str, ...] = ()
        self.key_rects: dict[str, QRectF] = {}
        self.guide: KeyGuide | None = None
        self.label_mode = "auto"
        self.practice_mode = "english"
        self.show_hands = True
        self.guidance = True
        self.theme = "light"
        self.flash_key_id: str | None = None
        self.flash_correct: bool | None = None
        self._upcoming: list[KeyGuide] = []
        self._hand_rigs: dict[str, HandRig] = {}
        self._hand_rig_key: tuple[int, int, bool] | None = None
        self._motions = {"left": HandMotion(), "right": HandMotion()}
        self._ghosts: dict[str, tuple | None] = {}
        self._stale: set[str] = set()  # hands whose image lags their pose
        self._fade = 1.0
        self._fade_to = 1.0
        self._hand_clock = QElapsedTimer()
        self._hand_timer = QTimer(self)
        self._hand_timer.setInterval(16)
        self._hand_timer.timeout.connect(self._advance_hands)
        self.setMinimumHeight(360)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_guide(self, guide: KeyGuide) -> None:
        self.set_upcoming([guide])

    def set_upcoming(self, guides: Sequence[KeyGuide]) -> None:
        """The key to press now, followed by the next few after it.

        Only the first is lit; the rest let the hands move ahead of the text.
        """

        self._upcoming = list(guides)[: len(AHEAD_WEIGHTS)]
        self.guide = self._upcoming[0] if self._upcoming else None
        self._retarget_hands(animate=True)
        self.update()

    def set_lit_keys(self, key_ids: Sequence[str]) -> None:
        """Light these keys (a shortcut chord), each in its finger's colour."""

        self._lit = tuple(key_ids)
        self.update()

    def set_label_mode(self, label_mode: str) -> None:
        self.label_mode = label_mode
        self.update()

    def set_practice_mode(self, practice_mode: str) -> None:
        self.practice_mode = practice_mode
        self.update()

    def set_show_hands(self, show_hands: bool) -> None:
        if show_hands == self.show_hands:
            return
        self.show_hands = show_hands
        self._retarget_hands(animate=False)
        self.update()

    def set_guidance(self, visible: bool) -> None:
        """Show or hide the hands and the lit target (mistakes still flash)."""

        self.guidance = visible
        self._fade_to = 1.0 if visible else 0.0
        if self.isVisible() and self.show_hands:
            self._start_hand_timer()
        else:
            self._fade = self._fade_to
        self.update()

    def set_theme(self, theme: str) -> None:
        self.theme = theme
        self._ghosts.clear()
        self.update()

    def finish_hand_animation(self) -> None:
        """Jump the hands to their target pose (used by tests and screenshots)."""

        self._hand_timer.stop()
        for motion in self._motions.values():
            motion.finish()
        self._fade = self._fade_to
        self._ghosts.clear()
        self._stale.clear()
        self.update()

    def flash_key(self, key_id: str | None, correct: bool) -> None:
        self.flash_key_id = key_id
        self.flash_correct = correct if key_id else None
        self.update()

    def clear_flash(self) -> None:
        self.flash_key_id = None
        self.flash_correct = None
        self.update()

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), self._color("window_bg"))

        self._layout_keys()
        self._draw_keyboard_base(painter)
        self._draw_key_faces(painter)
        if self.show_hands and self._fade > 0.01:
            painter.setOpacity(self._fade)
            self._draw_hands(painter)
            painter.setOpacity(1.0)
        self._draw_key_labels(painter)

    def _layout_keys(self) -> None:
        row_count = max(spec.row for spec in self.key_specs) + 1
        hand_rows = HAND_ROWS if self.show_hands else 0.0
        # Rows of the main block are centred on each other; the arrow cluster
        # hangs to the right of it and does not take part in the centring.
        row_widths = {
            row: max(
                spec.x + spec.width
                for spec in self.key_specs
                if spec.row == row and spec.id not in ARROW_KEYS
            )
            for row in range(row_count)
        }
        block_units = max(row_widths.values())
        max_units = max(spec.x + spec.width for spec in self.key_specs)
        row_offsets = {
            row: (block_units - width) / 2.0 for row, width in row_widths.items()
        }
        gap_units = 0.14

        margin_x = 28.0
        margin_y = 28.0
        available_w = max(1.0, self.width() - margin_x * 2)
        available_h = max(1.0, self.height() - margin_y * 2)
        unit_from_w = available_w / max_units
        unit_from_h = available_h / (
            row_count + gap_units * (row_count - 1) + hand_rows
        )
        unit = min(unit_from_w, unit_from_h)
        key_h = unit * 0.86
        gap = unit * gap_units
        total_w = max_units * unit
        total_h = row_count * key_h + (row_count - 1) * gap
        start_x = (self.width() - total_w) / 2.0
        start_y = (self.height() - total_h - hand_rows * unit) / 2.0

        self.key_rects.clear()
        for spec in self.key_specs:
            offset = 0.0 if spec.id in ARROW_KEYS else row_offsets[spec.row]
            x = start_x + (offset + spec.x) * unit
            y = start_y + spec.row * (key_h + gap)
            width = spec.width * unit - gap * 0.45
            self.key_rects[spec.id] = QRectF(x, y, width, key_h)

    def _draw_keyboard_base(self, painter: QPainter) -> None:
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._color("board"))
        board = self._keyboard_bounds().adjusted(-18, -18, 18, 18)
        painter.drawRoundedRect(board, 24, 24)
        painter.restore()

    def _key_highlight(self, spec) -> QColor | None:
        """The vivid colour a key is lit with right now, if any."""

        if spec.id == self.flash_key_id and self.flash_correct is not None:
            return self._color("correct" if self.flash_correct else "wrong")
        if spec.id in self._lit:
            return self._color(f"finger_{spec.finger}" if spec.finger else "accent")
        if not self.guidance:
            return None
        if self.guide and spec.id == self.guide.shift_key_id:
            return self._color(f"finger_{self.guide.shift_finger}")
        if self.guide and spec.id == self.guide.base_key_id:
            return self._target_finger_color()
        return None

    def _draw_key_faces(self, painter: QPainter) -> None:
        lit = []
        painter.save()
        for spec in self.key_specs:
            rect = self.key_rects[spec.id]
            radius = rect.height() * 0.2
            highlight = self._key_highlight(spec)
            if highlight is not None:
                lit.append((rect, radius, highlight))
                continue
            # The border carries the colour of the finger that owns the key.
            border = (
                self._color(f"finger_{spec.finger}", 210)
                if spec.finger
                else self._color("key_border")
            )
            painter.setPen(QPen(border, 1.5))
            painter.setBrush(self._color("key_special" if spec.special else "key"))
            painter.drawRoundedRect(rect, radius, radius)

        # Lit keys: one flat, saturated colour.
        painter.setPen(Qt.PenStyle.NoPen)
        for rect, radius, color in lit:
            painter.setBrush(color)
            painter.drawRoundedRect(rect, radius, radius)
        painter.restore()

    def _draw_key_labels(self, painter: QPainter) -> None:
        for spec in self.key_specs:
            rect = self.key_rects[spec.id]
            highlight = self._key_highlight(spec)
            text = self._color("text")
            if highlight is not None:
                luma = (
                    0.299 * highlight.red()
                    + 0.587 * highlight.green()
                    + 0.114 * highlight.blue()
                )
                bright = luma > 150
                text = QColor("#05070a" if bright else "#ffffff")

            painter.save()
            font = QFont("Segoe UI", max(8, int(rect.height() * 0.28)))
            if spec.width > 1.8:
                font.setPointSize(max(8, int(rect.height() * 0.24)))
            font.setBold(highlight is not None)
            painter.setFont(font)
            painter.setPen(text)
            mode = self._effective_label_mode()
            # With two labels every character key is laid out like a real
            # keycap: English in the top-left corner, zhuyin bottom-right.
            paired = mode == "both" and not spec.special and spec.width <= 1.8
            inset_x = rect.width() * 0.17
            inset_y = rect.height() * 0.1
            corner = rect.adjusted(inset_x, inset_y, -inset_x, -inset_y)
            painter.drawText(
                corner if paired else rect,
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
                if paired
                else Qt.AlignmentFlag.AlignCenter,
                label_for_key(spec, mode),
            )
            if paired and spec.zhuyin:
                small = QFont(font)
                small.setBold(False)
                small.setPointSizeF(max(7.0, font.pointSize() * 0.8))
                painter.setFont(small)
                if highlight is None:
                    painter.setPen(self._color("muted"))
                painter.drawText(
                    corner,
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom,
                    spec.zhuyin,
                )
            if spec.id in {"f", "j"}:
                ridge = QColor(text)
                ridge.setAlpha(180)
                ridge_rect = QRectF(
                    rect.center().x() - rect.width() * 0.14,
                    rect.bottom() - rect.height() * 0.24,
                    rect.width() * 0.28,
                    max(2.0, rect.height() * 0.035),
                )
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(ridge)
                painter.drawRoundedRect(ridge_rect, 2, 2)
            painter.restore()

    def _effective_label_mode(self) -> str:
        if self.label_mode in ("english", "zhuyin", "both"):
            return self.label_mode
        if self.practice_mode == "zhuyin":
            return "zhuyin"
        return "english"

    def _hand_targets(self) -> dict[str, dict[str, str]]:
        """What each hand presses for the current key."""

        steps = steps_for(self._upcoming[:1])
        return {hand: (steps[hand][0] if steps[hand] else {}) for hand in steps}

    @property
    def _hand_now(self) -> dict[str, HandPose]:
        return {
            hand: motion.pose(0.0)
            for hand, motion in self._motions.items()
            if motion.ready
        }

    def _retarget_hands(self, animate: bool) -> None:
        self._layout_keys()
        rig_key = (self.width(), self.height(), self.show_hands)
        if rig_key != self._hand_rig_key:
            self._hand_rigs = {
                hand: build_rig(hand, self.key_rects) for hand in ("left", "right")
            }
            self._hand_rig_key = rig_key
            animate = False
        steps = steps_for(self._upcoming)
        animate = animate and self.show_hands and self.isVisible()
        for hand, rig in self._hand_rigs.items():
            pose = target_pose(rig, self.key_rects, steps[hand])
            motion = self._motions[hand]
            if animate and motion.ready:
                motion.retarget(pose)
            else:
                motion.snap(pose)
                self._ghosts[hand] = None
        if any(not motion.settled for motion in self._motions.values()):
            self._start_hand_timer()

    def _start_hand_timer(self) -> None:
        if not self._hand_timer.isActive():
            self._hand_clock.start()
            self._hand_timer.start()

    def _advance_hands(self, dt: float | None = None) -> None:
        """One animation frame; ``dt`` (seconds) is measured unless given."""

        if dt is None:
            dt = min(0.05, self._hand_clock.restart() / 1000.0)
        busy = False
        for hand, motion in self._motions.items():
            if motion.settled:
                continue
            busy = motion.step(dt) or busy
            self._stale.add(hand)  # also redraws the settled frame sharply
        if self._fade != self._fade_to:
            step = dt / HAND_FADE_SECONDS
            if self._fade < self._fade_to:
                self._fade = min(self._fade_to, self._fade + step)
            else:
                self._fade = max(self._fade_to, self._fade - step)
            busy = busy or self._fade != self._fade_to
        if not busy:
            self._hand_timer.stop()
        self.update()

    def _draw_hands(self, painter: QPainter) -> None:
        if not self.key_rects:
            return
        if (self.width(), self.height(), self.show_hands) != self._hand_rig_key:
            self._retarget_hands(animate=False)
        style = None
        size = (float(self.width()), float(self.height()))
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for hand, rig in self._hand_rigs.items():
            motion = self._motions[hand]
            if self._ghosts.get(hand) is None or hand in self._stale:
                self._stale.discard(hand)
                style = style or GhostStyle(
                    fill=self._color("hand_fill"),
                    outline=self._color("hand_outline", 240),
                    glow=self._color("hand_glow"),
                    fill_alpha=0.16 if self.theme == "light" else 0.38,
                    glow_alpha=0.0,
                )
                pose = motion.pose(
                    HAND_LIFT_MM * rig.scale, HAND_LIFT_SPEED_MM * rig.scale
                )
                ghost = render_ghost(
                    solve_hand(rig, pose),
                    size,
                    self.devicePixelRatioF(),
                    style,
                    quality=1.0 if motion.settled else 0.7,
                )
                self._ghosts[hand] = (ghost,) if ghost else ()
            for image, rect in self._ghosts[hand]:
                painter.drawImage(rect, image)

    def _keyboard_bounds(self) -> QRectF:
        if not self.key_rects:
            return QRectF()
        left = min(rect.left() for rect in self.key_rects.values())
        top = min(rect.top() for rect in self.key_rects.values())
        right = max(rect.right() for rect in self.key_rects.values())
        bottom = max(rect.bottom() for rect in self.key_rects.values())
        return QRectF(left, top, right - left, bottom - top)

    def _color(self, name: str, alpha: int | None = None) -> QColor:
        color = QColor(THEMES[self.theme][name])
        if alpha is not None:
            color.setAlpha(alpha)
        return color

    def _target_finger_color(self, alpha: int | None = None) -> QColor:
        if not self.guide:
            return self._color("accent", alpha)
        return self._color(f"finger_{self.guide.finger}", alpha)


class _MenuButton(QPushButton):
    """The three-line button in the top-left corner (drawn, not a glyph)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.color = QColor("#7a8599")
        self.hover = QColor("#e9edf5")
        self.setFixedSize(32, 32)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("選單 (F4)")

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        if self.underMouse() or self.isDown():
            painter.setBrush(self.hover)
            painter.drawRoundedRect(QRectF(self.rect()), 8, 8)
        painter.setBrush(self.color)
        for row in range(3):
            painter.drawRoundedRect(QRectF(8, 10 + row * 5.5, 16, 2), 1, 1)


class TypeFasterWindow(QWidget):
    """The practice window: text line, feedback, keyboard, summary and menu.

    Without ``profile_path`` nothing is read from or written to disk.
    """

    def __init__(
        self,
        profile_path: Path | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        super().__init__()
        app = QApplication.instance()
        if app is not None:
            app.setStyle("Fusion")
            family = load_windows_cjk_font()
            if family:
                font = app.font()
                font.setFamily(family)
                app.setFont(font)
        self.controller = PracticeController(profile_path, clock=clock)
        self.menu_open = False
        self._held_shifts: set[str] = set()
        self._announce_recovery = self.controller.recovered

        self.setWindowTitle("TypeFaster")
        self.setObjectName("rootWindow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAutoFillBackground(True)
        self.setMinimumSize(980, 680)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.menu_button = _MenuButton()
        self.menu_button.clicked.connect(lambda: self._show_menu(not self.menu_open))
        self.text_line = TextLine()
        self.hint_label = QLabel()
        self.hint_label.setObjectName("hintLabel")
        self.status_label = QLabel()
        self.status_label.setObjectName("statusLabel")
        self.canvas = KeyboardCanvas()
        self.programmer_panel = ProgrammerTrainingPanel(
            session=self.controller.drill.session
        )
        self.shortcut_canvas = KeyboardCanvas(extended=True)
        self.shortcut_canvas.set_show_hands(False)
        self.shortcut_canvas.set_label_mode("english")
        # Keys always arrive at the window, which forwards them to the panel.
        self.programmer_panel.setFocusProxy(self)
        self.programmer_panel.restart_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.programmer_panel.restart_button.clicked.connect(self._light_shortcut)
        self.progress_page = ProgressPage()
        self.progress_page.selected.connect(self._show_progress)
        self.progress_page.closed.connect(self._show_practice)
        self.text_page = CustomTextPage()
        self.text_page.accepted.connect(self._use_text)
        self.text_page.cancelled.connect(self._show_practice)
        self.stack = QStackedWidget()
        self._build_layout()

        self.summary_card = SummaryCard(self._practice_page)
        self.backdrop = Backdrop(self)
        self.backdrop.clicked.connect(lambda: self._show_menu(False))
        self.menu = MenuPanel(self)
        self.menu.changed.connect(self._menu_changed)
        self.menu.triggered.connect(self._menu_action)
        self._menu_slide = QPropertyAnimation(self.menu, b"pos", self)
        self._menu_slide.setDuration(MENU_SLIDE_MS)
        self._menu_slide.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._flash_timer = QTimer(self)
        self._flash_timer.setSingleShot(True)
        self._flash_timer.timeout.connect(self.canvas.clear_flash)
        self._ticker = QTimer(self)
        self._ticker.setInterval(TICK_MS)
        self._ticker.timeout.connect(self._tick)
        self._ticker.start()

        self._apply_settings()
        if self._announce_recovery:
            self._set_hint("先前的進度檔無法讀取，已另存備份並重新開始", error=False)
        else:
            self._offer_placement()

    # -- theme and settings -----------------------------------------------

    @property
    def theme(self) -> str:
        return "dark" if self.controller.dark else "light"

    def _apply_settings(self) -> None:
        controller = self.controller
        self.canvas.set_label_mode(controller.labels)
        self.canvas.set_practice_mode(controller.content_id)
        self.canvas.set_show_hands(controller.hands != "off")
        self.stack.setCurrentIndex(1 if controller.screen == "shortcuts" else 0)
        self._sync_menu()
        self._apply_theme()
        self._refresh()
        self._light_shortcut()

    def _sync_menu(self) -> None:
        controller = self.controller
        self.menu.set_values(
            controller.screen, controller.labels, controller.hands, controller.dark
        )

    def _apply_theme(self) -> None:
        theme = THEMES[self.theme]
        self.canvas.set_theme(self.theme)
        self.shortcut_canvas.set_theme(self.theme)
        self.menu.apply_theme(theme)
        self.summary_card.apply_theme(theme)
        self.progress_page.apply_theme(theme)
        self.menu_button.color = QColor(theme["muted"])
        self.menu_button.hover = QColor(theme["board"])
        self.menu_button.update()
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor(theme["window_bg"]))
        palette.setColor(QPalette.ColorRole.Base, QColor(theme["window_bg"]))
        palette.setColor(QPalette.ColorRole.WindowText, QColor(theme["text"]))
        palette.setColor(QPalette.ColorRole.Text, QColor(theme["text"]))
        palette.setColor(QPalette.ColorRole.Button, QColor(theme["key"]))
        palette.setColor(QPalette.ColorRole.ButtonText, QColor(theme["text"]))
        self.setPalette(palette)
        self.setStyleSheet(
            f"""
            #rootWindow {{
                background: {theme["window_bg"]};
                color: {theme["text"]};
            }}
            QWidget {{
                background: {theme["window_bg"]};
                color: {theme["text"]};
                font-family: "Microsoft JhengHei UI", "Microsoft JhengHei", "Segoe UI", sans-serif;
                font-size: 14px;
            }}
            QLabel {{
                background: transparent;
            }}
            #hintLabel {{
                font-size: 14px;
                color: {theme["muted"]};
            }}
            #hintLabel[state="error"] {{
                color: {theme["wrong"]};
                font-weight: 600;
            }}
            #statusLabel,
            #footerLabel {{
                font-size: 12px;
                color: {theme["muted"]};
            }}
            QPushButton {{
                background-color: {theme["key"]};
                color: {theme["text"]};
                border: 1px solid {theme["key_border"]};
                border-radius: 8px;
                padding: 6px 12px;
            }}
            QPushButton:hover {{
                background-color: {theme["key_special"]};
            }}
            QPushButton:disabled {{
                color: {theme["muted"]};
            }}
            #pageTab:checked {{
                background-color: {theme["accent"]};
                color: {theme["accent_text"]};
                font-weight: 600;
            }}
            #pageTitle {{
                font-size: 22px;
                font-weight: 700;
            }}
            #pageHeading {{
                font-weight: 600;
            }}
            #pageFigure {{
                font-size: 24px;
                font-weight: 700;
            }}
            #pageNote {{
                font-size: 12px;
                color: {theme["muted"]};
            }}
            QPlainTextEdit {{
                background-color: {theme["key"]};
                border: 1px solid {theme["key_border"]};
                border-radius: 8px;
                padding: 10px;
                font-family: "Consolas", "Microsoft JhengHei UI", monospace;
                font-size: 15px;
            }}
            QComboBox {{
                background-color: {theme["key"]};
                border: 1px solid {theme["key_border"]};
                border-radius: 8px;
                padding: 5px 10px;
            }}
            """
        )
        self._color_text_line()

    def _color_text_line(self) -> None:
        theme = THEMES[self.theme]
        finger = self.controller.session.current_guide.finger
        self.text_line.set_colors(
            QColor(theme["text"]),
            QColor(theme["muted"]),
            QColor(theme[f"finger_{finger}"]),
            QColor(theme["wrong"]),
        )

    # -- layout -----------------------------------------------------------

    def _build_layout(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        top = QHBoxLayout()
        top.setContentsMargins(16, 14, 16, 0)
        top.addWidget(self.menu_button)
        top.addStretch(1)
        root.addLayout(top)

        self._practice_page = QWidget()
        practice = QVBoxLayout(self._practice_page)
        practice.setContentsMargins(28, 0, 28, 14)
        practice.setSpacing(4)
        practice.addWidget(self.text_line)
        for label in (self.hint_label, self.status_label):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            practice.addWidget(label)
        self.hint_label.setFixedHeight(24)
        practice.addWidget(self.canvas, 1)
        footer = QLabel(
            "Esc 離開   ·   F1 手   ·   F2 標籤   ·   F3 深色   ·   F4 選單"
            "   ·   F5 程度檢測   ·   F6 進度"
        )
        footer.setObjectName("footerLabel")
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        practice.addWidget(footer)
        self.stack.addWidget(self._practice_page)
        shortcut_page = QWidget()
        shortcuts = QVBoxLayout(shortcut_page)
        shortcuts.setContentsMargins(0, 0, 0, 14)
        shortcuts.setSpacing(0)
        shortcuts.addWidget(self.programmer_panel)
        shortcuts.addWidget(self.shortcut_canvas, 1)
        self.stack.addWidget(shortcut_page)
        self.stack.addWidget(self.progress_page)
        self.stack.addWidget(self.text_page)
        root.addWidget(self.stack, 1)

    # -- what is on screen ------------------------------------------------

    def _refresh(self) -> None:
        """Show the session's current prompt, target and upcoming keys."""

        session = self.controller.session
        self.text_line.set_prompt(session.prompt, session.position)
        self._color_text_line()
        self.canvas.set_upcoming(
            [build_key_guide(target) for target in session.upcoming(LOOK_AHEAD)]
        )
        self.canvas.set_guidance(self.controller.guidance_visible())
        self._update_status()

    # -- the other pages --------------------------------------------------

    @property
    def _away(self) -> bool:
        """Whether something other than practice fills the window."""

        return self.stack.currentWidget() in (self.progress_page, self.text_page)

    def _leave_practice(self, page: QWidget) -> None:
        self._show_menu(False)
        self.controller.pause()
        self._held_shifts.clear()
        self.stack.setCurrentWidget(page)

    def _show_practice(self) -> None:
        shortcuts = self.controller.screen == "shortcuts"
        self.stack.setCurrentIndex(1 if shortcuts else 0)
        self.controller.resume()
        self._sync_menu()
        self.setFocus()

    def _show_progress(self, content: str = "") -> None:
        content = content or (
            "shortcuts"
            if self.controller.screen == "shortcuts"
            else self.controller.content_id
        )
        self._leave_practice(self.progress_page)
        self.progress_page.show_report(
            content, self.controller.report(content), THEMES[self.theme]
        )
        self.setFocus()

    def _edit_text(self) -> None:
        self._leave_practice(self.text_page)
        self.text_page.open(self.controller.custom_text)

    def _use_text(self, text: str) -> None:
        if not self.controller.set_custom_text(text):
            return
        self._show_screen()
        self._show_practice()

    def _start_placement(self) -> None:
        if not self.controller.start_placement():
            return
        self._show_menu(False)
        self._show_screen()
        self._show_practice()
        self._set_hint("程度檢測：照平常的速度打，太難時會自動結束（Esc 取消）", error=False)

    def _cancel_placement(self) -> None:
        self.controller.cancel_placement()
        self._show_screen()

    def _offer_placement(self) -> None:
        if self.controller.suggests_placement():
            self._set_hint("已經會打字？按 F5 做兩分鐘內的程度檢測，跳過熟悉的鍵", error=False)

    def _show_screen(self) -> None:
        """Bring the practice widgets in line with the controller."""

        controller = self.controller
        self.summary_card.hide()
        self._set_hint("")
        self.text_line.clear_error()
        self.stack.setCurrentIndex(1 if controller.screen == "shortcuts" else 0)
        self.canvas.set_practice_mode(controller.content_id)
        self._refresh()
        self._offer_placement()

    def _menu_action(self, name: str) -> None:
        if name == "placement":
            self._start_placement()
        elif name == "progress":
            self._show_progress()
        elif name == "edit_text":
            self._edit_text()

    def _light_shortcut(self) -> None:
        """Light the keys of the chord the shortcut drill is asking for."""

        snapshot = self.programmer_panel.snapshot
        keys: tuple[str, ...] = ()
        if snapshot.input_kind == "shortcut" and not snapshot.lesson_completed:
            try:
                keys = keys_for_shortcut(snapshot.expected_input or "")
            except ValueError:
                keys = ()
        self.shortcut_canvas.set_lit_keys(keys)

    def _update_status(self) -> None:
        status = self.controller.status()
        seconds = math.ceil(status.remaining - 1e-9)
        unit = "鍵/分" if status.unit == "kpm" else "WPM"
        self.status_label.setText(
            f"{seconds // 60:02d}:{seconds % 60:02d}   "
            f"{status.speed:.0f} {unit}   {status.accuracy * 100:.0f}%"
        )

    def _set_hint(self, text: str, error: bool = True) -> None:
        self.hint_label.setText(text)
        self.hint_label.setProperty("state", "error" if text and error else "")
        self.hint_label.style().unpolish(self.hint_label)
        self.hint_label.style().polish(self.hint_label)

    def _tick(self) -> None:
        if self.controller.screen == "shortcuts":
            return
        summary = self.controller.tick()
        if summary is not None:
            self._show_summary(summary)
        self._update_status()

    def _show_summary(self, summary: RoundSummary) -> None:
        notice = ""
        if self.controller.save_failed:
            notice = "進度無法存檔，這次的結果只保留到關閉程式為止"
        self.canvas.clear_flash()
        self.summary_card.show_summary(
            summary,
            self.controller.history(),
            self.controller.key_accuracy(),
            THEMES[self.theme],
            notice,
        )

    def _next_round(self) -> None:
        self.controller.next_round()
        self._show_screen()

    # -- menu -------------------------------------------------------------

    def _show_menu(self, show: bool) -> None:
        if show == self.menu_open:
            return
        self.menu_open = show
        self._menu_slide.stop()
        if not show:
            self.menu.hide()
            self.backdrop.hide()
            if not self._away:
                self.controller.resume()
            self._take_focus()
            return
        self.controller.pause()
        self._sync_menu()
        self.backdrop.capture(self, animate=True)
        home = QPoint(*MENU_HOME)
        self.menu.move(home - QPoint(14, 0))
        self.menu.show()
        self.menu.raise_()
        self._menu_slide.setStartValue(self.menu.pos())
        self._menu_slide.setEndValue(home)
        self._menu_slide.start()
        self.setFocus()

    def _recapture_backdrop(self) -> None:
        if not self.menu_open:
            return
        self.menu.hide()
        self.backdrop.capture(self)
        self.menu.show()
        self.menu.raise_()

    def _menu_changed(self, kind: str, value: object) -> None:
        controller = self.controller
        if kind == "screen":
            if value == "custom" and not controller.custom_text:
                self._edit_text()
                return
            controller.set_screen(str(value))
            self._show_screen()
            if self.menu_open:
                controller.pause()
        elif kind == "labels":
            controller.set_labels(str(value))
            self.canvas.set_label_mode(controller.labels)
        elif kind == "hands":
            controller.set_hands(str(value))
            self.canvas.set_show_hands(controller.hands != "off")
            self.canvas.set_guidance(controller.guidance_visible())
        elif kind == "dark":
            controller.set_dark(bool(value))
            self._apply_theme()
        self.canvas.finish_hand_animation()
        self._sync_menu()
        self._recapture_backdrop()
        self._take_focus()

    def _take_focus(self) -> None:
        editing = self.stack.currentWidget() is self.text_page
        (self.text_page.editor if editing and not self.menu_open else self).setFocus()

    @staticmethod
    def _after(choices: tuple[str, ...], current: str) -> str:
        return choices[(choices.index(current) + 1) % len(choices)]

    # -- events -----------------------------------------------------------

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.isAutoRepeat():
            return
        key = event.key()
        controller = self.controller
        if key == Qt.Key.Key_Shift:
            side = SHIFT_SCAN_CODES.get(event.nativeScanCode())
            if side:
                self._held_shifts.add(side)
            if (
                controller.screen == "shortcuts"
                and not self.menu_open
                and not self._away
            ):
                self.programmer_panel.keyPressEvent(event)
            return
        if key == Qt.Key.Key_F4:
            self._show_menu(not self.menu_open)
            return
        if key == Qt.Key.Key_Escape:
            if self.menu_open:
                self._show_menu(False)
            elif self._away:
                self._show_practice()
            elif controller.placing:
                self._cancel_placement()
            else:
                self.close()
            return
        if key == Qt.Key.Key_F3:
            self._menu_changed("dark", not controller.dark)
            return
        if self.menu_open:
            return
        if self._away:
            if key == Qt.Key.Key_F6:
                self._show_practice()
            return
        if controller.screen == "shortcuts":
            if key == Qt.Key.Key_F6:
                self._show_progress()
                return
            finished = self.programmer_panel.snapshot.lesson_completed
            self.programmer_panel.keyPressEvent(event)
            snapshot = self.programmer_panel.snapshot
            if snapshot.lesson_completed and not finished:
                controller.finish_drill(snapshot)
            self._light_shortcut()
            return
        if key == Qt.Key.Key_F5:
            self._start_placement()
            return
        if key == Qt.Key.Key_F6:
            self._show_progress()
            return
        if key == Qt.Key.Key_F1:
            self._menu_changed("hands", self._after(HAND_MODES, controller.hands))
            return
        if key == Qt.Key.Key_F2:
            self._menu_changed("labels", self._after(LABEL_CHOICES, controller.labels))
            return
        if not self.summary_card.isHidden():
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._next_round()
            return

        text = event.text()
        blocked = (
            Qt.KeyboardModifier.ControlModifier
            | Qt.KeyboardModifier.AltModifier
            | Qt.KeyboardModifier.MetaModifier
        )
        if len(text) != 1 or not text.isprintable() or event.modifiers() & blocked:
            return
        held = next(iter(self._held_shifts)) if len(self._held_shifts) == 1 else None
        if len(self._held_shifts) == 2:
            # Both Shifts down includes the wrong one, so it counts as wrong.
            needed = controller.session.current_guide.shift_key_id
            held = next((s for s in sorted(self._held_shifts) if s != needed), None)
        keystroke = controller.press(text, held)
        if keystroke is not None:
            self._after_press(keystroke)

    def _after_press(self, keystroke: Keystroke) -> None:
        self._announce_recovery = False
        self._refresh()
        if keystroke.correct:
            self._set_hint("")
            self.text_line.clear_error()
        else:
            self._set_hint(self.controller.error_hint(keystroke))
            self.text_line.flash_error()
            self.canvas.flash_key(keystroke.typed_key_id, correct=False)
            self._flash_timer.start(WRONG_FLASH_MS)
        summary = self.controller.session.summary
        if keystroke.round_done and summary is not None:
            self._show_summary(summary)

    def keyReleaseEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Shift and not event.isAutoRepeat():
            side = SHIFT_SCAN_CODES.get(event.nativeScanCode())
            if side:
                self._held_shifts.discard(side)
            else:
                self._held_shifts.clear()
        super().keyReleaseEvent(event)

    def focusOutEvent(self, event) -> None:
        self._held_shifts.clear()
        super().focusOutEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(THEMES[self.theme]["window_bg"]))
        super().paintEvent(event)

    def mousePressEvent(self, event) -> None:
        self.setFocus()
        super().mousePressEvent(event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if not self.summary_card.isHidden():
            self.summary_card.setGeometry(self._practice_page.rect())
        self._recapture_backdrop()

    def closeEvent(self, event) -> None:
        self.controller.save()
        super().closeEvent(event)


def check() -> int:
    """Draw every practice screen once: proves an installed copy is complete."""

    window = TypeFasterWindow()
    window.show()
    for content in ("zhuyin", "code", "english"):
        window.controller.set_screen(content)
        window._show_screen()
        if window.grab().isNull():
            return 1
    window.close()
    return 0


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("TypeFaster")
    if "--check" in sys.argv[1:]:
        return check()
    data_dir = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.AppDataLocation
    )
    window = TypeFasterWindow(Path(data_dir) / "profile.json")
    window.show()
    window.raise_()
    window.activateWindow()
    window.setFocus()
    return app.exec()
