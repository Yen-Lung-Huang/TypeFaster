"""Practice on text the player brings along."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

from typefaster.core.adaptive.content import Progress
from typefaster.core.adaptive.corpus import parse_english
from typefaster.core.adaptive.generator import Prompt
from typefaster.core.adaptive.session import AdaptiveSession
from typefaster.core.adaptive.stats import KeyStats

MAX_CHARACTERS = 50_000
_LINE_KEYS = 80
# What word processors and web pages put in place of the keys on a keyboard.
_PLAIN = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2010": "-",
        "\u2011": "-",
        "\u2013": "-",
        "\u2014": "-",
        "\u2212": "-",
        "\u2026": "...",
        "\u00a0": " ",
        "\u3000": " ",
        "\t": " ",
        "\ufeff": "",
        "\u200b": "",
    }
)


@dataclass(frozen=True)
class CustomText:
    lines: tuple[str, ...]
    skipped: int  # lines with characters that no single key types


def parse_text(text: str) -> CustomText:
    """Typeable lines of ``text``: plain spacing, and long lines split up."""

    lines: list[str] = []
    skipped = 0
    for raw in text[:MAX_CHARACTERS].splitlines():
        words = raw.translate(_PLAIN).split()
        if not words:
            continue
        if not all(word.isascii() and word.isprintable() for word in words):
            skipped += 1
            continue
        line = ""
        for word in words:
            if line and len(line) + 1 + len(word) > _LINE_KEYS:
                lines.append(line)
                line = ""
            line = f"{line} {word}" if line else word
        lines.append(line)
    return CustomText(tuple(lines), skipped)


class CustomSession(AdaptiveSession):
    """Goes through the lines in order, then starts over."""

    def __init__(
        self,
        lines: tuple[str, ...],
        stats: KeyStats,
        rng: random.Random | None = None,
        today: Callable[[], int | None] | None = None,
        first: int = 0,
    ) -> None:
        if not lines:
            raise ValueError("no lines to practise")
        self._lines = lines
        self._next = first % len(lines)
        super().__init__("custom", stats, Progress("custom"), rng, today)

    @property
    def line(self) -> int:
        """The index of the line being typed."""

        return int(self.prompt.sources[0][0])

    def next_round(self) -> None:
        # Go on with the line the last round stopped at.
        self._next = self.line
        super().next_round()

    def _generate(self) -> Prompt:
        entry = parse_english(self._lines[self._next], "custom")
        source = (str(self._next),)
        self._next = (self._next + 1) % len(self._lines)
        return Prompt("custom", entry.targets, entry.groups, (source,))

    def _tracked(self) -> tuple[str, ...]:
        return tuple(sid for sid in self.stats.sids() if sid != " ")


__all__ = ["MAX_CHARACTERS", "CustomSession", "CustomText", "parse_text"]
