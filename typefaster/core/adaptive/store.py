"""Reading and writing a player's progress as one JSON file."""

from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field
from pathlib import Path

from typefaster.core.adaptive.content import CONTENTS, Progress
from typefaster.core.adaptive.session import RoundSummary
from typefaster.core.adaptive.stats import KeyStats

VERSION = 1
MAX_ROUNDS = 500


@dataclass
class Profile:
    stats: dict[str, KeyStats]
    progress: dict[str, Progress]
    rounds: list[dict] = field(default_factory=list)
    recovered: bool = False
    settings: dict = field(default_factory=dict)
    # Practice that has no keys to unlock keeps its statistics here.
    shortcuts: KeyStats = field(default_factory=KeyStats)
    custom: KeyStats = field(default_factory=KeyStats)
    custom_text: str = ""


def _fresh(recovered: bool = False) -> Profile:
    return Profile(
        stats={content_id: KeyStats() for content_id in CONTENTS},
        progress={content_id: Progress(content_id) for content_id in CONTENTS},
        recovered=recovered,
    )


def new_profile() -> Profile:
    """A profile with nothing practised yet."""

    return _fresh()


def load_profile(path: Path) -> Profile:
    """The saved profile, or a fresh one.

    A file that cannot be understood is moved aside to ``<name>.bak`` and the
    returned profile has ``recovered`` set, so the caller can tell the player.
    """

    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return _fresh()
    except (OSError, UnicodeDecodeError):
        return _set_aside(path)
    try:
        data = json.loads(text)
    except ValueError:
        return _set_aside(path)
    if not isinstance(data, dict) or data.get("version") != VERSION:
        return _set_aside(path)

    profile = _fresh()
    stats = data.get("stats")
    progress = data.get("progress")
    levels = data.get("levels")
    for content_id in CONTENTS:
        if isinstance(stats, dict):
            profile.stats[content_id] = KeyStats.from_dict(stats.get(content_id))
        profile.progress[content_id] = Progress(
            content_id, _count(progress, content_id), _count(levels, content_id)
        )
    profile.shortcuts = KeyStats.from_dict(data.get("shortcuts"))
    profile.custom = KeyStats.from_dict(data.get("custom"))
    text = data.get("custom_text")
    if isinstance(text, str):
        profile.custom_text = text
    rounds = data.get("rounds")
    if isinstance(rounds, list):
        kept = [entry for entry in rounds if _usable_round(entry)]
        profile.rounds = kept[-MAX_ROUNDS:]
    settings = data.get("settings")
    if isinstance(settings, dict):
        profile.settings = settings
    return profile


def _count(values: object, content_id: str) -> int:
    count = values.get(content_id) if isinstance(values, dict) else 0
    return count if isinstance(count, int) and not isinstance(count, bool) else 0


def _usable_round(entry: object) -> bool:
    if not isinstance(entry, dict) or not isinstance(entry.get("content"), str):
        return False
    speed = entry.get("speed")
    if isinstance(speed, bool) or not isinstance(speed, (int, float)):
        return False
    return math.isfinite(speed) and speed >= 0


def _set_aside(path: Path) -> Profile:
    try:
        os.replace(path, path.with_name(path.name + ".bak"))
    except OSError:
        pass
    return _fresh(recovered=True)


def save_profile(path: Path, profile: Profile) -> bool:
    """Write the profile; ``False`` (never an exception) if it cannot be saved."""

    path = Path(path)
    data = {
        "version": VERSION,
        "stats": {key: stats.to_dict() for key, stats in profile.stats.items()},
        "progress": {
            key: progress.unlocked_count for key, progress in profile.progress.items()
        },
        "levels": {key: progress.level for key, progress in profile.progress.items()},
        "shortcuts": profile.shortcuts.to_dict(),
        "custom": profile.custom.to_dict(),
        "custom_text": profile.custom_text,
        "rounds": profile.rounds[-MAX_ROUNDS:],
        "settings": profile.settings,
    }
    temporary = path.with_name(path.name + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(temporary, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, ensure_ascii=False)
        os.replace(temporary, path)
    except (OSError, TypeError, ValueError):
        return False
    return True


def record_round(profile: Profile, summary: RoundSummary, when: str) -> None:
    profile.rounds.append(
        {
            "when": when,
            "content": summary.content_id,
            "seconds": summary.seconds,
            "speed": summary.speed,
            "unit": summary.speed_unit,
            "accuracy": summary.accuracy,
            "correct": summary.correct,
            "total": summary.total,
        }
    )
    del profile.rounds[:-MAX_ROUNDS]
