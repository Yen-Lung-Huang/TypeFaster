"""Adaptive practice: rounds, per-key statistics, unlocking and persistence."""

from typefaster.core.adaptive.content import CONTENTS, Progress, get_content
from typefaster.core.adaptive.corpus import Group
from typefaster.core.adaptive.generator import Prompt
from typefaster.core.adaptive.session import AdaptiveSession, Keystroke, RoundSummary
from typefaster.core.adaptive.stats import KeyStats, stat_id
from typefaster.core.adaptive.store import (
    Profile,
    load_profile,
    record_round,
    save_profile,
)

__all__ = [
    "CONTENTS",
    "AdaptiveSession",
    "Group",
    "KeyStats",
    "Keystroke",
    "Profile",
    "Progress",
    "Prompt",
    "RoundSummary",
    "get_content",
    "load_profile",
    "record_round",
    "save_profile",
    "stat_id",
]
