from __future__ import annotations

from itertools import pairwise

import pytest

from typefaster.core.layout import (
    get_extended_key_specs,
    get_key_specs,
    keys_for_shortcut,
)
from typefaster.core.programmer_training import load_programmer_curriculum

FUNCTION_ROW_IDS = ("esc",) + tuple(f"f{n}" for n in range(1, 13))
ARROW_IDS = ("up", "down", "left", "right")
EPS = 1e-6


def _extended() -> dict[str, object]:
    return {spec.id: spec for spec in get_extended_key_specs()}


def test_get_key_specs_is_unchanged() -> None:
    specs = get_key_specs()

    assert len(specs) == 58
    assert [sum(1 for spec in specs if spec.row == row) for row in range(5)] == [14, 14, 13, 12, 5]
    assert {spec.row for spec in specs} == {0, 1, 2, 3, 4}
    ids = [spec.id for spec in specs]
    assert ids[0] == "backquote"
    assert ids[-5:] == ["left_ctrl", "left_alt", "space", "right_alt", "right_ctrl"]
    by_id = {spec.id: spec for spec in specs}
    assert by_id["q"].row == 1
    assert by_id["left_shift"].row == 3
    assert by_id["space"].row == 4
    assert not set(ids) & (set(FUNCTION_ROW_IDS) | set(ARROW_IDS))


def test_extended_ids_are_unique_and_cached() -> None:
    specs = get_extended_key_specs()
    ids = [spec.id for spec in specs]

    assert len(ids) == len(set(ids))
    assert len(specs) == len(get_key_specs()) + len(FUNCTION_ROW_IDS) + len(ARROW_IDS)
    assert get_extended_key_specs() is specs


def test_extended_keeps_every_old_key_one_row_down() -> None:
    extended = _extended()

    for old in get_key_specs():
        new = extended[old.id]
        assert new.row == old.row + 1
        assert (new.text, new.value, new.x, new.width) == (old.text, old.value, old.x, old.width)
        assert (new.hand, new.finger, new.zhuyin, new.special) == (
            old.hand,
            old.finger,
            old.zhuyin,
            old.special,
        )


def test_function_row_is_on_row_zero_in_order_without_overlap() -> None:
    extended = _extended()
    row_zero = [spec for spec in get_extended_key_specs() if spec.row == 0]
    main_right = max(spec.x + spec.width for spec in get_key_specs())

    assert tuple(spec.id for spec in row_zero) == FUNCTION_ROW_IDS
    assert [spec.text for spec in row_zero] == ["Esc"] + [f"F{n}" for n in range(1, 13)]
    for left, right in pairwise(row_zero):
        assert left.x + left.width < right.x
    assert row_zero[0].x == 0.0
    assert row_zero[-1].x + row_zero[-1].width <= main_right + EPS
    for spec in row_zero:
        assert spec.special is True
        assert spec.value is None
        assert spec.zhuyin is None
        assert spec.hand in ("left", "right")
        assert spec.finger is not None
    assert (extended["esc"].hand, extended["esc"].finger) == ("left", "pinky")

    # Group gaps (after Esc, F4, F8) are wider than the gaps inside a group.
    gaps = [right.x - (left.x + left.width) for left, right in pairwise(row_zero)]
    group_gaps = [gaps[0], gaps[4], gaps[8]]
    inner_gaps = [gap for index, gap in enumerate(gaps) if index not in (0, 4, 8)]
    assert min(group_gaps) > max(inner_gaps)


def test_arrow_keys_form_an_inverted_t_right_of_the_main_block() -> None:
    extended = _extended()
    up, down, left, right = (extended[key_id] for key_id in ARROW_IDS)
    bottom_row = max(spec.row for spec in get_extended_key_specs())

    assert [spec.text for spec in (up, down, left, right)] == ["↑", "↓", "←", "→"]
    assert down.row == left.row == right.row == bottom_row
    assert up.row == down.row - 1
    assert up.x == down.x
    assert up.width == down.width
    assert left.x + left.width <= down.x
    assert down.x + down.width <= right.x
    for arrow in (up, down, left, right):
        assert arrow.hand == "right"
        assert arrow.finger in ("index", "middle", "ring")
        assert arrow.special is True
        assert arrow.value is None
        assert arrow.zhuyin is None
        same_row = [
            spec
            for spec in get_extended_key_specs()
            if spec.row == arrow.row and spec.id not in ARROW_IDS
        ]
        assert same_row
        assert all(spec.x + spec.width <= arrow.x for spec in same_row)


def test_every_builtin_shortcut_resolves_to_existing_ids() -> None:
    extended = _extended()
    targets = load_programmer_curriculum().lesson("shortcuts").targets

    assert targets
    for shortcut in targets:
        key_ids = keys_for_shortcut(shortcut)
        assert key_ids, shortcut
        assert all(key_id in extended for key_id in key_ids), shortcut


def test_shortcut_examples_are_in_press_order() -> None:
    assert keys_for_shortcut("F12") == ("f12",)
    assert keys_for_shortcut("Alt+Up") == ("left_alt", "up")
    assert keys_for_shortcut("Alt+Down") == ("left_alt", "down")
    assert keys_for_shortcut("Ctrl+/") == ("left_ctrl", "slash")
    assert keys_for_shortcut("Ctrl+P") == ("left_ctrl", "p")
    assert keys_for_shortcut("Ctrl+Shift+F") == ("left_ctrl", "right_shift", "f")


def test_shift_is_on_the_opposite_hand_from_the_final_key() -> None:
    # F12 is a right-hand key, F is a left-hand key.
    assert keys_for_shortcut("Shift+F12") == ("left_shift", "f12")
    assert keys_for_shortcut("Shift+F") == ("right_shift", "f")
    assert keys_for_shortcut("Shift+F1") == ("right_shift", "f1")
    # Space is on both thumbs: fall back to the left Shift.
    assert keys_for_shortcut("Shift+Space") == ("left_shift", "space")


def test_shortcut_parsing_is_case_insensitive_and_accepts_control() -> None:
    assert keys_for_shortcut("ctrl+shift+f") == keys_for_shortcut("Ctrl+Shift+F")
    assert keys_for_shortcut("CONTROL+z") == ("left_ctrl", "z")
    assert keys_for_shortcut(" Alt + up ") == ("left_alt", "up")


@pytest.mark.parametrize("shortcut", ["Ctrl+Hyper", "Banana", "", "Ctrl+", "Ctrl+F13"])
def test_unknown_key_name_raises_value_error(shortcut: str) -> None:
    with pytest.raises(ValueError):
        keys_for_shortcut(shortcut)
