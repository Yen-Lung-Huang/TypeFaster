from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

from typefaster.core.layout import build_key_guide
from typefaster.gui.app import KeyboardCanvas
from typefaster.gui.hand3d import (
    FINGERS,
    GhostStyle,
    build_rig,
    pose_for_keys,
    render_ghost,
    rest_pose,
    solve_hand,
)


def _canvas(theme: str = "light") -> KeyboardCanvas:
    QApplication.instance() or QApplication([])
    canvas = KeyboardCanvas()
    canvas.resize(1180, 520)
    canvas.set_theme(theme)
    canvas._layout_keys()
    return canvas


def _tip(skeleton, finger: str) -> tuple[float, float]:
    x, y, _ = skeleton.joints[finger][3]
    return float(x), float(y)


@pytest.mark.parametrize(
    ("hand", "homes"),
    [
        ("left", {"pinky": "a", "ring": "s", "middle": "d", "index": "f"}),
        ("right", {"index": "j", "middle": "k", "ring": "l", "pinky": "semicolon"}),
    ],
)
def test_resting_fingertips_sit_on_the_home_row(
    hand: str, homes: dict[str, str]
) -> None:
    rects = _canvas().key_rects
    rig = build_rig(hand, rects)

    skeleton = solve_hand(rig, rest_pose(rig))

    for finger, key_id in homes.items():
        assert rects[key_id].contains(*_tip(skeleton, finger))
    assert rects["space"].contains(*_tip(skeleton, "thumb"))


@pytest.mark.parametrize(
    ("hand", "finger", "key_id"),
    [
        ("left", "ring", "2"),
        ("left", "index", "b"),
        ("left", "pinky", "left_shift"),
        ("right", "pinky", "backspace"),
        ("right", "index", "y"),
    ],
)
def test_active_finger_reaches_its_key_with_plausible_bones(
    hand: str, finger: str, key_id: str
) -> None:
    rects = _canvas().key_rects
    rig = build_rig(hand, rects)

    skeleton = solve_hand(rig, pose_for_keys(rig, rects, {finger: key_id}))

    assert rects[key_id].contains(*_tip(skeleton, finger))
    for name in FINGERS:
        bones = np.linalg.norm(np.diff(skeleton.joints[name], axis=0), axis=1)
        assert np.all(bones > 0)
        assert skeleton.joints[name][:, 2].min() > -1.0  # nothing sinks below the keys


def test_hands_mirror_each_other() -> None:
    rects = _canvas().key_rects
    left = build_rig("left", rects)
    right = build_rig("right", rects)
    middle = (rects["g"].center().x() + rects["h"].center().x()) / 2

    assert left.origin[0] < middle < right.origin[0]
    assert left.origin[1] == pytest.approx(right.origin[1])
    assert left.scale == pytest.approx(right.scale)


def test_ghost_covers_fingertips_and_tints_the_active_finger() -> None:
    rects = _canvas().key_rects
    rig = build_rig("left", rects)
    skeleton = solve_hand(rig, pose_for_keys(rig, rects, {"index": "f"}))
    style = GhostStyle(
        fill=QColor("#111827"), outline=QColor("#f8fafc"), glow=QColor("#38bdf8")
    )

    rendered = render_ghost(
        skeleton, (1180.0, 520.0), 1.0, style, {"index": QColor("#ff0000")}
    )

    assert rendered is not None
    image, rect = rendered
    colors = {}
    for finger in ("index", "middle"):
        x, y = _tip(skeleton, finger)
        colors[finger] = image.pixelColor(int(x - rect.x()), int(y - rect.y()))
        assert colors[finger].alpha() > 100
    assert colors["index"].red() > colors["index"].blue()
    assert colors["middle"].blue() > colors["middle"].red()
    assert image.pixelColor(2, 2).alpha() == 0


def test_overlapping_fingers_keep_an_outline_at_equal_height() -> None:
    from typefaster.gui.hand_mesh import load_hand_mesh

    rects = _canvas().key_rects
    rig = build_rig("left", rects)
    skeleton = solve_hand(rig, pose_for_keys(rig, rects, {"ring": "2"}))
    # Force overlap independently of the pose solver's finger spacing.
    pinky = load_hand_mesh("left").finger_share[:, FINGERS.index("pinky")]
    skeleton.vertices[:, 0] += pinky * 5 * rig.scale
    skeleton.vertices[:, 2] = 10
    style = GhostStyle(QColor("black"), QColor("white"), QColor("black"), glow_alpha=0)
    image, box = render_ghost(skeleton, (1180, 520), 1, style)
    key = rects["a"]
    for dy in (-10, 0, 10):
        y = int(key.center().y() + dy - box.y())
        start = int(key.left() - box.x())
        row = [image.pixelColor(x, y) for x in range(start, start + 45)]
        assert all(color.alpha() > 0 for color in row)
        assert max(color.red() for color in row) > 150


def test_rejects_unknown_inputs() -> None:
    rects = _canvas().key_rects
    rig = build_rig("left", rects)

    with pytest.raises(ValueError, match="unsupported hand"):
        build_rig("center", rects)
    with pytest.raises(ValueError, match="unknown finger"):
        pose_for_keys(rig, rects, {"toe": "f"})
    with pytest.raises(ValueError, match="unknown target key"):
        pose_for_keys(rig, rects, {"index": "missing"})


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_canvas_moves_hands_to_shifted_targets(theme: str) -> None:
    canvas = _canvas(theme)
    canvas.set_guide(build_key_guide("O"))
    canvas.finish_hand_animation()

    image = canvas.grab().toImage()

    assert image.size() == canvas.size()
    assert canvas._hand_targets() == {
        "left": {"pinky": "left_shift"},
        "right": {"ring": "o"},
    }
    ring = solve_hand(canvas._hand_rigs["right"], canvas._hand_now["right"])
    assert canvas.key_rects["o"].contains(*_tip(ring, "ring"))
