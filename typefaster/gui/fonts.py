from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QFontDatabase


def load_windows_cjk_font() -> str | None:
    """Register a Windows CJK font when Qt did not discover it itself."""

    if sys.platform != "win32":
        return None
    fonts = Path("C:/Windows/Fonts")
    for filename in ("msjh.ttc", "mingliu.ttc"):
        path = fonts / filename
        if not path.exists():
            continue
        font_id = QFontDatabase.addApplicationFont(str(path))
        families = QFontDatabase.applicationFontFamilies(font_id)
        if families:
            return families[0]
    return None


__all__ = ["load_windows_cjk_font"]
