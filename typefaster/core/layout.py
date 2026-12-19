from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

Hand = Literal["left", "right", "both"]
Finger = Literal["pinky", "ring", "middle", "index", "thumb"]

HAND_LABELS = {
    "left": "Left hand",
    "right": "Right hand",
    "both": "Both thumbs",
}

FINGER_LABELS = {
    "pinky": "Pinky",
    "ring": "Ring finger",
    "middle": "Middle finger",
    "index": "Index finger",
    "thumb": "Thumb",
}

ZHUYIN_MAPPING = {
    "1": "ㄅ",
    "q": "ㄆ",
    "a": "ㄇ",
    "z": "ㄈ",
    "2": "ㄉ",
    "w": "ㄊ",
    "s": "ㄋ",
    "x": "ㄌ",
    "3": "ˇ",
    "e": "ㄍ",
    "d": "ㄎ",
    "c": "ㄏ",
    "4": "ˋ",
    "r": "ㄐ",
    "f": "ㄑ",
    "v": "ㄒ",
    "5": "ㄓ",
    "t": "ㄔ",
    "g": "ㄕ",
    "b": "ㄖ",
    "6": "ˊ",
    "y": "ㄗ",
    "h": "ㄘ",
    "n": "ㄙ",
    "7": "˙",
    "u": "ㄧ",
    "j": "ㄨ",
    "m": "ㄩ",
    "8": "ㄚ",
    "i": "ㄛ",
    "k": "ㄜ",
    ",": "ㄝ",
    "9": "ㄞ",
    "o": "ㄟ",
    "l": "ㄠ",
    ".": "ㄡ",
    "0": "ㄢ",
    "p": "ㄣ",
    ";": "ㄤ",
    "/": "ㄥ",
    "-": "ㄦ",
}

SHIFT_CHAR_MAPPING = {
    "~": "`",
    "!": "1",
    "@": "2",
    "#": "3",
    "$": "4",
    "%": "5",
    "^": "6",
    "&": "7",
    "*": "8",
    "(": "9",
    ")": "0",
    "_": "-",
    "+": "=",
    "{": "[",
    "}": "]",
    "|": "\\",
    ":": ";",
    '"': "'",
    "<": ",",
    ">": ".",
    "?": "/",
}


@dataclass(frozen=True)
class KeySpec:
    id: str
    text: str
    value: str | None
    row: int
    x: float
    width: float
    hand: Hand | None = None
    finger: Finger | None = None
    zhuyin: str | None = None
    special: bool = False


@dataclass(frozen=True)
class KeyGuide:
    target: str
    base_key_id: str
    base_key_text: str
    hand: Hand
    finger: Finger
    shift_key_id: str | None = None
    shift_hand: Hand | None = None
    shift_finger: Finger | None = None
    is_zhuyin: bool = False

    @property
    def finger_id(self) -> str:
        return f"{self.hand}_{self.finger}"

    @property
    def shift_finger_id(self) -> str | None:
        if self.shift_hand and self.shift_finger:
            return f"{self.shift_hand}_{self.shift_finger}"
        return None

    @property
    def instruction(self) -> str:
        if self.hand == "both" and self.finger == "thumb":
            base = f"Both thumbs -> {self.base_key_text}"
        else:
            base = (
                f"{HAND_LABELS[self.hand]} {FINGER_LABELS[self.finger]}"
                f" -> {self.base_key_text}"
            )
        if self.shift_key_id and self.shift_hand and self.shift_finger:
            shift = f"{HAND_LABELS[self.shift_hand]} {FINGER_LABELS[self.shift_finger]} -> Shift"
            return f"{shift} + {base}"
        return base


def _key_id(value: str) -> str:
    if value == " ":
        return "space"
    names = {
        "`": "backquote",
        "-": "minus",
        "=": "equal",
        "[": "left_bracket",
        "]": "right_bracket",
        "\\": "backslash",
        ";": "semicolon",
        "'": "quote",
        ",": "comma",
        ".": "period",
        "/": "slash",
    }
    return names.get(value, value.lower())


def _append_row(specs: list[KeySpec], row: int, keys: list[tuple[str, str | None, float]]) -> None:
    x = 0.0
    for text, value, width in keys:
        if value is None:
            spec_id = text.lower().replace(" ", "_")
        else:
            spec_id = _key_id(value)
        hand, finger = FINGER_BY_KEY_ID.get(spec_id, (None, None))
        specs.append(
            KeySpec(
                id=spec_id,
                text=text,
                value=value,
                row=row,
                x=x,
                width=width,
                hand=hand,
                finger=finger,
                zhuyin=ZHUYIN_MAPPING.get(value.lower()) if value else None,
                special=value is None,
            )
        )
        x += width + 0.14


FINGER_BY_KEY_ID: dict[str, tuple[Hand, Finger]] = {
    "backquote": ("left", "pinky"),
    "1": ("left", "pinky"),
    "q": ("left", "pinky"),
    "a": ("left", "pinky"),
    "z": ("left", "pinky"),
    "tab": ("left", "pinky"),
    "caps": ("left", "pinky"),
    "left_shift": ("left", "pinky"),
    "2": ("left", "ring"),
    "w": ("left", "ring"),
    "s": ("left", "ring"),
    "x": ("left", "ring"),
    "3": ("left", "middle"),
    "e": ("left", "middle"),
    "d": ("left", "middle"),
    "c": ("left", "middle"),
    "4": ("left", "index"),
    "5": ("left", "index"),
    "r": ("left", "index"),
    "t": ("left", "index"),
    "f": ("left", "index"),
    "g": ("left", "index"),
    "v": ("left", "index"),
    "b": ("left", "index"),
    "6": ("right", "index"),
    "7": ("right", "index"),
    "y": ("right", "index"),
    "u": ("right", "index"),
    "h": ("right", "index"),
    "j": ("right", "index"),
    "n": ("right", "index"),
    "m": ("right", "index"),
    "8": ("right", "middle"),
    "i": ("right", "middle"),
    "k": ("right", "middle"),
    "comma": ("right", "middle"),
    "9": ("right", "ring"),
    "o": ("right", "ring"),
    "l": ("right", "ring"),
    "period": ("right", "ring"),
    "0": ("right", "pinky"),
    "minus": ("right", "pinky"),
    "equal": ("right", "pinky"),
    "p": ("right", "pinky"),
    "left_bracket": ("right", "pinky"),
    "right_bracket": ("right", "pinky"),
    "backslash": ("right", "pinky"),
    "semicolon": ("right", "pinky"),
    "quote": ("right", "pinky"),
    "slash": ("right", "pinky"),
    "backspace": ("right", "pinky"),
    "enter": ("right", "pinky"),
    "right_shift": ("right", "pinky"),
    "space": ("both", "thumb"),
}


@lru_cache(maxsize=1)
def get_key_specs() -> tuple[KeySpec, ...]:
    specs: list[KeySpec] = []
    _append_row(
        specs,
        0,
        [
            ("`", "`", 1.0),
            ("1", "1", 1.0),
            ("2", "2", 1.0),
            ("3", "3", 1.0),
            ("4", "4", 1.0),
            ("5", "5", 1.0),
            ("6", "6", 1.0),
            ("7", "7", 1.0),
            ("8", "8", 1.0),
            ("9", "9", 1.0),
            ("0", "0", 1.0),
            ("-", "-", 1.0),
            ("=", "=", 1.0),
            ("Backspace", None, 2.0),
        ],
    )
    _append_row(
        specs,
        1,
        [
            ("Tab", None, 1.45),
            ("Q", "q", 1.0),
            ("W", "w", 1.0),
            ("E", "e", 1.0),
            ("R", "r", 1.0),
            ("T", "t", 1.0),
            ("Y", "y", 1.0),
            ("U", "u", 1.0),
            ("I", "i", 1.0),
            ("O", "o", 1.0),
            ("P", "p", 1.0),
            ("[", "[", 1.0),
            ("]", "]", 1.0),
            ("\\", "\\", 1.55),
        ],
    )
    _append_row(
        specs,
        2,
        [
            ("Caps", None, 1.75),
            ("A", "a", 1.0),
            ("S", "s", 1.0),
            ("D", "d", 1.0),
            ("F", "f", 1.0),
            ("G", "g", 1.0),
            ("H", "h", 1.0),
            ("J", "j", 1.0),
            ("K", "k", 1.0),
            ("L", "l", 1.0),
            (";", ";", 1.0),
            ("'", "'", 1.0),
            ("Enter", None, 2.35),
        ],
    )
    _append_row(
        specs,
        3,
        [
            ("Shift", None, 2.25),
            ("Z", "z", 1.0),
            ("X", "x", 1.0),
            ("C", "c", 1.0),
            ("V", "v", 1.0),
            ("B", "b", 1.0),
            ("N", "n", 1.0),
            ("M", "m", 1.0),
            (",", ",", 1.0),
            (".", ".", 1.0),
            ("/", "/", 1.0),
            ("Shift", None, 2.85),
        ],
    )
    # Give duplicate special keys stable ids after row construction.
    corrected: list[KeySpec] = []
    shift_seen = 0
    for spec in specs:
        if spec.text == "Shift":
            shift_seen += 1
            spec_id = "left_shift" if shift_seen == 1 else "right_shift"
            hand, finger = FINGER_BY_KEY_ID[spec_id]
            corrected.append(
                KeySpec(
                    id=spec_id,
                    text=spec.text,
                    value=spec.value,
                    row=spec.row,
                    x=spec.x,
                    width=spec.width,
                    hand=hand,
                    finger=finger,
                    special=True,
                )
            )
        elif spec.text == "Backspace":
            corrected.append(_replace_special(spec, "backspace"))
        elif spec.text == "Tab":
            corrected.append(_replace_special(spec, "tab"))
        elif spec.text == "Caps":
            corrected.append(_replace_special(spec, "caps"))
        elif spec.text == "Enter":
            corrected.append(_replace_special(spec, "enter"))
        else:
            corrected.append(spec)
    _append_row(
        corrected,
        4,
        [
            ("Ctrl", None, 1.25),
            ("Alt", None, 1.25),
            ("Space", " ", 6.65),
            ("Alt", None, 1.25),
            ("Ctrl", None, 1.25),
        ],
    )
    final: list[KeySpec] = []
    alt_seen = 0
    ctrl_seen = 0
    for spec in corrected:
        if spec.text == "Alt":
            alt_seen += 1
            spec_id = "left_alt" if alt_seen == 1 else "right_alt"
            final.append(_replace_special(spec, spec_id, hand="left" if alt_seen == 1 else "right", finger="thumb"))
        elif spec.text == "Ctrl":
            ctrl_seen += 1
            spec_id = "left_ctrl" if ctrl_seen == 1 else "right_ctrl"
            final.append(
                _replace_special(
                    spec,
                    spec_id,
                    hand="left" if ctrl_seen == 1 else "right",
                    finger="pinky",
                )
            )
        else:
            final.append(spec)
    return tuple(final)


def _replace_special(
    spec: KeySpec,
    spec_id: str,
    hand: Hand | None = None,
    finger: Finger | None = None,
) -> KeySpec:
    mapped_hand, mapped_finger = FINGER_BY_KEY_ID.get(spec_id, (hand, finger))
    return KeySpec(
        id=spec_id,
        text=spec.text,
        value=spec.value,
        row=spec.row,
        x=spec.x,
        width=spec.width,
        hand=mapped_hand,
        finger=mapped_finger,
        special=True,
    )


def _spec_by_id() -> dict[str, KeySpec]:
    return {spec.id: spec for spec in get_key_specs()}


def key_id_for_text(text: str) -> str | None:
    if not text:
        return None
    if text in SHIFT_CHAR_MAPPING:
        return _key_id(SHIFT_CHAR_MAPPING[text])
    if text == " ":
        return "space"
    if text.isalpha() and len(text) == 1:
        return text.lower()
    if len(text) == 1:
        return _key_id(text)
    return None


def build_key_guide(target: str) -> KeyGuide:
    if not target:
        raise ValueError("target must not be empty")

    is_zhuyin = target in ZHUYIN_MAPPING.values()
    shift_required = False
    if is_zhuyin:
        base_value = next(key for key, value in ZHUYIN_MAPPING.items() if value == target)
    elif target in SHIFT_CHAR_MAPPING:
        base_value = SHIFT_CHAR_MAPPING[target]
        shift_required = True
    elif target.isalpha():
        base_value = target.lower()
        shift_required = target.isupper()
    else:
        base_value = target

    base_key_id = key_id_for_text(base_value)
    if base_key_id is None:
        raise ValueError(f"unsupported target: {target!r}")

    specs = _spec_by_id()
    spec = specs[base_key_id]
    if not spec.hand or not spec.finger:
        raise ValueError(f"key has no finger mapping: {target!r}")

    shift_key_id: str | None = None
    shift_hand: Hand | None = None
    shift_finger: Finger | None = None
    if shift_required:
        if spec.hand == "left":
            shift_key_id = "right_shift"
        elif spec.hand == "right":
            shift_key_id = "left_shift"
        else:
            shift_key_id = None
        if shift_key_id:
            shift_spec = specs[shift_key_id]
            shift_hand = shift_spec.hand
            shift_finger = shift_spec.finger

    return KeyGuide(
        target=target,
        base_key_id=base_key_id,
        base_key_text=spec.text,
        hand=spec.hand,
        finger=spec.finger,
        shift_key_id=shift_key_id,
        shift_hand=shift_hand,
        shift_finger=shift_finger,
        is_zhuyin=is_zhuyin,
    )


def label_for_key(spec: KeySpec, label_mode: str) -> str:
    if label_mode == "zhuyin" and spec.zhuyin:
        return spec.zhuyin
    if label_mode == "english" and spec.value:
        return spec.text
    if label_mode == "default":
        return spec.text
    return spec.text


# --- Extended keyboard (function row + arrow keys) -------------------------
#
# Only the "editor shortcuts" content needs these keys; get_key_specs() stays
# the 5-row main block and is not affected by anything below.

_KEY_GAP = 0.14  # same inter-key gap _append_row uses
_ARROW_BLOCK_GAP = 0.5  # space between the main block and the arrow cluster

# Finger convention: each function key belongs to the finger that owns the
# number-row column beneath it, the mapping most touch-typing charts use.
#   left hand : Esc, F1 pinky - F2 ring - F3 middle - F4, F5 index
#   right hand: F6, F7 index - F8 middle - F9 ring - F10, F11, F12 pinky
# Arrows use the right hand resting on the inverted T: index on Left, middle
# on Down (reaching up for Up), ring on Right.
_FUNCTION_ROW: tuple[tuple[tuple[str, Hand, Finger], ...], ...] = (
    (("Esc", "left", "pinky"),),
    (
        ("F1", "left", "pinky"),
        ("F2", "left", "ring"),
        ("F3", "left", "middle"),
        ("F4", "left", "index"),
    ),
    (
        ("F5", "left", "index"),
        ("F6", "right", "index"),
        ("F7", "right", "index"),
        ("F8", "right", "middle"),
    ),
    (
        ("F9", "right", "ring"),
        ("F10", "right", "pinky"),
        ("F11", "right", "pinky"),
        ("F12", "right", "pinky"),
    ),
)

# (id, label, row offset from the bottom row, column in the cluster, finger)
_ARROW_KEYS: tuple[tuple[str, str, int, int, Finger], ...] = (
    ("up", "↑", -1, 1, "middle"),
    ("left", "←", 0, 0, "index"),
    ("down", "↓", 0, 1, "middle"),
    ("right", "→", 0, 2, "ring"),
)


@lru_cache(maxsize=1)
def get_extended_key_specs() -> tuple[KeySpec, ...]:
    """Main block shifted one row down, plus a function row and arrow keys."""
    main = get_key_specs()
    main_width = max(spec.x + spec.width for spec in main)

    key_count = sum(len(group) for group in _FUNCTION_ROW)
    inner_gaps = key_count - len(_FUNCTION_ROW)
    group_gap = (main_width - key_count - inner_gaps * _KEY_GAP) / (len(_FUNCTION_ROW) - 1)

    extended: list[KeySpec] = []
    x = 0.0
    for group in _FUNCTION_ROW:
        for text, hand, finger in group:
            extended.append(
                KeySpec(
                    id=text.lower(),
                    text=text,
                    value=None,
                    row=0,
                    x=round(x, 4),
                    width=1.0,
                    hand=hand,
                    finger=finger,
                    special=True,
                )
            )
            x += 1.0 + _KEY_GAP
        x += group_gap - _KEY_GAP

    extended.extend(
        KeySpec(
            id=spec.id,
            text=spec.text,
            value=spec.value,
            row=spec.row + 1,
            x=spec.x,
            width=spec.width,
            hand=spec.hand,
            finger=spec.finger,
            zhuyin=spec.zhuyin,
            special=spec.special,
        )
        for spec in main
    )

    bottom_row = max(spec.row for spec in main) + 1
    arrow_x = main_width + _ARROW_BLOCK_GAP
    for spec_id, text, row_offset, column, finger in _ARROW_KEYS:
        extended.append(
            KeySpec(
                id=spec_id,
                text=text,
                value=None,
                row=bottom_row + row_offset,
                x=round(arrow_x + column * (1.0 + _KEY_GAP), 4),
                width=1.0,
                hand="right",
                finger=finger,
                special=True,
            )
        )
    return tuple(extended)


_SHORTCUT_MODIFIERS = {
    "ctrl": "left_ctrl",
    "control": "left_ctrl",
    "alt": "left_alt",
    "shift": "left_shift",
}

_SHORTCUT_KEY_ALIASES = {
    "escape": "esc",
    "spacebar": "space",
    "return": "enter",
    "capslock": "caps",
}


def _shortcut_key_id(name: str, known_ids: set[str]) -> str:
    lowered = name.lower()
    candidate = _SHORTCUT_KEY_ALIASES.get(lowered, lowered)
    if candidate in known_ids:
        return candidate
    if len(name) == 1:
        from_text = key_id_for_text(name)
        if from_text in known_ids:
            return from_text
    raise ValueError(f"unknown key in shortcut: {name!r}")


def keys_for_shortcut(shortcut: str) -> tuple[str, ...]:
    """Key ids to light for a shortcut such as "Ctrl+Shift+F", in press order.

    Ctrl and Alt use the left-hand keys. Shift uses the Shift on the opposite
    hand from the final key (left Shift when that key has no single hand).
    """
    names = [part.strip() for part in shortcut.split("+")]
    if not all(names):
        raise ValueError(f"malformed shortcut: {shortcut!r}")

    specs = {spec.id: spec for spec in get_extended_key_specs()}
    *modifier_names, final_name = names
    if final_name.lower() in _SHORTCUT_MODIFIERS:
        modifier_names, final_id, final_hand = names, None, None
    else:
        final_id = _shortcut_key_id(final_name, set(specs))
        final_hand = specs[final_id].hand

    key_ids: list[str] = []
    for name in modifier_names:
        lowered = name.lower()
        if lowered not in _SHORTCUT_MODIFIERS:
            raise ValueError(f"unknown modifier in shortcut: {name!r}")
        if lowered == "shift":
            key_id = "right_shift" if final_hand == "left" else "left_shift"
        else:
            key_id = _SHORTCUT_MODIFIERS[lowered]
        if key_id not in key_ids:
            key_ids.append(key_id)
    if final_id is not None:
        key_ids.append(final_id)
    return tuple(key_ids)
