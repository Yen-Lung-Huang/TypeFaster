"""What the practice screen does, with no widgets: clock, saving, settings."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from typefaster.core.adaptive import (
    CONTENTS,
    AdaptiveSession,
    CustomSession,
    KeyStats,
    Keystroke,
    PlacementSession,
    Profile,
    ProgressReport,
    RoundSummary,
    build_report,
    load_profile,
    parse_text,
    record_round,
    save_profile,
    stat_id,
)
from typefaster.core.adaptive.content import is_mastered
from typefaster.core.adaptive.store import new_profile
from typefaster.core.layout import ZHUYIN_MAPPING, build_key_guide
from typefaster.core.programmer_training import TrainingSnapshot
from typefaster.core.shortcut_drill import ShortcutDrill

SCREENS = ("english", "zhuyin", "code", "custom", "shortcuts")
LABEL_CHOICES = ("auto", "english", "zhuyin", "both")
HAND_MODES = ("on", "auto", "off")

_HANDS = {"left": "左手", "right": "右手", "both": ""}
_FINGERS = {
    "pinky": "小指",
    "ring": "無名指",
    "middle": "中指",
    "index": "食指",
    "thumb": "拇指",
}
_HEAT_MIN_SAMPLES = 5


@dataclass(frozen=True)
class Status:
    remaining: float
    speed: float
    unit: str
    accuracy: float


def sid_label(sid: str) -> str:
    """A statistics bucket as shown to the player."""

    if sid == "UPPER":
        return "大寫"
    if sid == " ":
        return "空白鍵"
    return sid


def unit_label(content_id: str) -> str:
    return {"zhuyin": "鍵/分", "shortcuts": "個/分"}.get(content_id, "WPM")


def _local_now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class PracticeController:
    """Runs adaptive rounds against a saved profile.

    ``profile_path=None`` keeps everything in memory (tests, previews).
    """

    def __init__(
        self,
        profile_path: Path | None = None,
        clock: Callable[[], float] = time.monotonic,
        now_iso: Callable[[], str] = _local_now,
    ) -> None:
        self._path = Path(profile_path) if profile_path is not None else None
        self._clock = clock
        self._now_iso = now_iso
        self.profile: Profile = (
            load_profile(self._path) if self._path is not None else new_profile()
        )
        self.recovered = self.profile.recovered
        self.save_failed = False
        self._sessions: dict[str, AdaptiveSession] = {}
        self._missed = False
        self._placement: PlacementSession | None = None
        self.drill = ShortcutDrill(self.profile.shortcuts, clock, self._today)

        settings = self.profile.settings
        self._screen = _choice(settings.get("screen"), SCREENS, "english")
        self._lines = parse_text(self.profile.custom_text).lines
        if self._screen == "custom" and not self._lines:
            self._screen = "english"
        self._labels = _choice(settings.get("labels"), LABEL_CHOICES, "auto")
        self._hands = _choice(settings.get("hands"), HAND_MODES, "on")
        dark = settings.get("dark")
        self._dark = dark if isinstance(dark, bool) else False
        self.content_id = (
            _choice(settings.get("content"), CONTENTS, "english")
            if self._screen == "shortcuts"
            else self._screen
        )

    # -- the round in play ------------------------------------------------

    @property
    def session(self) -> AdaptiveSession:
        if self._placement is not None:
            return self._placement
        session = self._sessions.get(self.content_id)
        if session is None and self.content_id == "custom":
            first = self.profile.settings.get("custom_line")
            session = CustomSession(
                self._lines,
                self.profile.custom,
                today=self._today,
                first=first if type(first) is int else 0,
            )
            self._sessions["custom"] = session
        elif session is None:
            session = AdaptiveSession(
                self.content_id,
                self.profile.stats[self.content_id],
                self.profile.progress[self.content_id],
                today=self._today,
            )
            self._sessions[self.content_id] = session
        return session

    # -- the placement test -----------------------------------------------

    @property
    def placing(self) -> bool:
        return self._placement is not None

    def suggests_placement(self) -> bool:
        """Whether this content has never been practised."""

        return (
            self.content_id in CONTENTS
            and not self.placing
            and not self.profile.progress[self.content_id].unlocked_count
            and not self.profile.stats[self.content_id].sids()
        )

    def start_placement(self) -> bool:
        if self._screen not in CONTENTS:
            return False
        self._sessions.pop(self.content_id, None)
        self._missed = False
        self._placement = PlacementSession(
            self.content_id,
            self.profile.stats[self.content_id],
            self.profile.progress[self.content_id],
            today=self._today,
        )
        return True

    def cancel_placement(self) -> None:
        self._placement = None
        self._missed = False

    # -- the player's own text --------------------------------------------

    @property
    def custom_text(self) -> str:
        return self.profile.custom_text

    def set_custom_text(self, text: str) -> bool:
        """Practise ``text``; ``False`` if it has nothing that can be typed."""

        lines = parse_text(text).lines
        if not lines:
            return False
        if text != self.profile.custom_text:
            self.profile.custom_text = text
            self.profile.settings["custom_line"] = 0
            self._sessions.pop("custom", None)
        self._lines = lines
        self.set_screen("custom")
        self.save()
        return True

    # -- shortcuts --------------------------------------------------------

    def finish_drill(self, snapshot: TrainingSnapshot) -> None:
        """Save a completed run of the shortcut drill."""

        started = self.drill.started_at
        seconds = max(0.0, self._clock() - started) if started is not None else 0.0
        # The clock starts at the first answer, so that one has no time.
        timed = max(0, snapshot.correct_count - 1)
        self._record(
            RoundSummary(
                content_id="shortcuts",
                seconds=seconds,
                speed=timed / (seconds / 60.0) if seconds else 0.0,
                speed_unit="cpm",
                accuracy=snapshot.accuracy / 100.0,
                correct=snapshot.correct_count,
                total=snapshot.total_count,
                weakest=(),
                unlocked=(),
            )
        )

    def _today(self) -> int | None:
        """A number that grows by one each calendar day, from the local date."""

        try:
            return date.fromisoformat(self._now_iso()[:10]).toordinal()
        except (TypeError, ValueError):
            return None

    def press(self, text: str, held_shift: str | None) -> Keystroke | None:
        if self._screen == "shortcuts":
            return None
        keystroke = self.session.submit(text, held_shift, self._clock())
        if keystroke is None:
            return None
        self._missed = not keystroke.correct
        if keystroke.round_done and self.session.summary is not None:
            self._record(self.session.summary)
        return keystroke

    def tick(self) -> RoundSummary | None:
        if self._screen == "shortcuts":
            return None
        summary = self.session.expire(self._clock())
        if summary is not None:
            self._record(summary)
        return summary

    def status(self) -> Status:
        session = self.session
        now = self._clock()
        if session.summary is not None:
            summary = session.summary
            return Status(0.0, summary.speed, summary.speed_unit, summary.accuracy)
        speed, accuracy = session.live(now)
        unit = "kpm" if self.content_id == "zhuyin" else "wpm"
        return Status(session.remaining(now), speed, unit, accuracy)

    def pause(self) -> None:
        self.session.pause(self._clock())
        self.drill.pause()

    def resume(self) -> None:
        self.session.resume(self._clock())

    def next_round(self) -> None:
        if self.placing:
            self.cancel_placement()
        else:
            self.session.next_round()
        self._missed = False

    # -- what to show -----------------------------------------------------

    def error_hint(self, keystroke: Keystroke) -> str:
        if keystroke.correct:
            return ""
        guide = build_key_guide(keystroke.target)
        if keystroke.wrong_shift:
            side = "左手" if guide.shift_key_id == "left_shift" else "右手"
            return f"請改用{side}的 Shift"
        typed = keystroke.typed
        if self.content_id == "zhuyin":
            typed = ZHUYIN_MAPPING.get(typed.lower(), typed)
        who = f"{_HANDS.get(guide.hand, '')}{_FINGERS.get(guide.finger, '')}"
        return f"按到 {_shown(typed)}，應該是 {_shown(keystroke.target)}（{who}）"

    def guidance_visible(self) -> bool:
        if self._hands == "on":
            return True
        if self._hands == "off":
            return False
        if self._missed:
            return True
        session = self.session
        return not is_mastered(stat_id(session.current_target), session.stats)

    def key_accuracy(self) -> dict[str, float]:
        stats = self._stats(self.content_id)
        result: dict[str, float] = {}
        for sid in stats.sids():
            if sid == "UPPER" or stats.samples(sid) < _HEAT_MIN_SAMPLES:
                continue
            try:
                key_id = build_key_guide(sid).base_key_id
            except (ValueError, KeyError):
                continue  # a key this keyboard does not have
            accuracy = stats.accuracy(sid)
            result[key_id] = min(accuracy, result.get(key_id, 1.0))
        return result

    def history(self) -> list[dict]:
        return [
            entry
            for entry in self.profile.rounds
            if entry.get("content") == self.content_id
        ]

    def report(self, content_id: str) -> ProgressReport:
        return build_report(
            [e for e in self.profile.rounds if e.get("content") == content_id],
            self._stats(content_id),
            self.profile.progress.get(content_id),
            self._today(),
        )

    # -- settings ---------------------------------------------------------

    @property
    def screen(self) -> str:
        return self._screen

    @property
    def labels(self) -> str:
        return self._labels

    @property
    def hands(self) -> str:
        return self._hands

    @property
    def dark(self) -> bool:
        return self._dark

    def set_screen(self, screen: str) -> None:
        screen = _choice(screen, SCREENS, self._screen)
        if screen == self._screen or (screen == "custom" and not self._lines):
            return
        self.cancel_placement()
        if self.content_id in self._sessions:
            # A round left half-way is thrown away, never recorded.
            self._sessions[self.content_id].next_round()
        self._missed = False
        self._screen = screen
        self.drill.pause()
        if screen != "shortcuts":
            self.content_id = screen
        self._store("screen", screen)

    def set_labels(self, labels: str) -> None:
        self._labels = _choice(labels, LABEL_CHOICES, self._labels)
        self._store("labels", self._labels)

    def set_hands(self, hands: str) -> None:
        self._hands = _choice(hands, HAND_MODES, self._hands)
        self._store("hands", self._hands)

    def set_dark(self, dark: bool) -> None:
        self._dark = bool(dark)
        self._store("dark", self._dark)

    def save(self) -> bool:
        if self._path is None:
            return True
        saved = save_profile(self._path, self.profile)
        self.save_failed = not saved
        return saved

    # -- internals --------------------------------------------------------

    def _store(self, name: str, value: object) -> None:
        self.profile.settings[name] = value
        self.profile.settings["content"] = self.content_id
        self.save()

    def _stats(self, content_id: str) -> KeyStats:
        if content_id == "custom":
            return self.profile.custom
        if content_id == "shortcuts":
            return self.profile.shortcuts
        return self.profile.stats[content_id]

    def _record(self, summary: RoundSummary) -> None:
        # A placement test is no ordinary round: its speed on isolated
        # symbols would spoil the comparison with the rounds around it.
        if not summary.placement:
            record_round(self.profile, summary, self._now_iso())
        if isinstance(self.session, CustomSession):
            self.profile.settings["custom_line"] = self.session.line
        self.save()


def _choice(value: object, allowed: tuple[str, ...], default: str) -> str:
    return value if isinstance(value, str) and value in allowed else default


def _shown(char: str) -> str:
    return "空白鍵" if char == " " else char


__all__ = [
    "HAND_MODES",
    "LABEL_CHOICES",
    "SCREENS",
    "PracticeController",
    "Status",
    "sid_label",
    "unit_label",
]
