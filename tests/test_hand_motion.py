from __future__ import annotations

import numpy as np
from PySide6.QtCore import QRectF

from typefaster.core.layout import build_key_guide, get_key_specs
from typefaster.gui.hand3d import FINGERS, build_rig, pose_for_keys
from typefaster.gui.hand_motion import (
    AHEAD_WEIGHTS,
    HandMotion,
    spring_step,
    steps_for,
    target_pose,
)


def _rects() -> dict[str, QRectF]:
    return {
        spec.id: QRectF(spec.x * 60 + spec.row * 14, spec.row * 60, spec.width * 56, 52)
        for spec in get_key_specs()
    }


def _guides(text: str):
    return [build_key_guide(char) for char in text]


def test_spring_reaches_the_target_without_overshoot() -> None:
    pos, vel, target = np.zeros(3), np.zeros(3), np.array([100.0, -40.0, 8.0])
    seen = []
    for _ in range(120):
        pos, vel = spring_step(pos, vel, target, 1 / 60)
        seen.append(pos.copy())
    assert np.allclose(pos, target, atol=0.05)
    assert max(p[0] for p in seen) <= 100.0 + 1e-6
    big_pos, _ = spring_step(np.zeros(3), np.zeros(3), target, 5.0)  # one huge step
    assert np.allclose(big_pos, target, atol=0.01)


def test_retarget_keeps_position_and_velocity() -> None:
    rects = _rects()
    rig = build_rig("left", rects)
    motion = HandMotion()
    motion.snap(pose_for_keys(rig, rects, {}))
    motion.retarget(pose_for_keys(rig, rects, {"index": "t"}))
    for _ in range(4):
        motion.step(1 / 60)
    before, speed = motion.pose(0.0), motion.velocity.copy()
    motion.retarget(pose_for_keys(rig, rects, {"pinky": "q"}))
    after = motion.pose(0.0)
    assert np.allclose(before.tips, after.tips)
    assert np.allclose(before.palm_shift, after.palm_shift)
    assert np.allclose(speed, motion.velocity) and not motion.settled
    while motion.step(1 / 60):
        pass
    final = pose_for_keys(rig, rects, {"pinky": "q"})
    assert np.allclose(motion.pose(0.0).tips, final.tips, atol=0.5)
    assert motion.settled


def test_steps_split_the_sequence_by_hand() -> None:
    steps = steps_for(_guides("fjA "))
    assert steps["left"] == [{"index": "f"}, {}, {"pinky": "a"}, {"thumb": "space"}]
    assert steps["right"] == [
        {},
        {"index": "j"},
        {"pinky": "right_shift"},
        {"thumb": "space"},
    ]


def test_idle_hand_leans_toward_its_next_key() -> None:
    rects = _rects()
    rig = build_rig("right", rects)
    index = FINGERS.index("index")
    home = rig.home_tips[index, :2]
    key = np.array([rects["u"].center().x(), rects["u"].center().y()])
    soon = target_pose(rig, rects, [{}, {"index": "u"}]).tips[index, :2]
    later = target_pose(rig, rects, [{}, {}, {}, {"index": "u"}]).tips[index, :2]
    full = np.hypot(*(key - home))
    assert 0.2 * full < np.hypot(*(soon - home)) < 0.95 * full
    assert 0 < np.hypot(*(later - home)) < np.hypot(*(soon - home))
    assert AHEAD_WEIGHTS[0] == 1.0 and list(AHEAD_WEIGHTS) == sorted(
        AHEAD_WEIGHTS, reverse=True
    )


def test_the_pressing_finger_stays_on_its_key() -> None:
    rects = _rects()
    rig = build_rig("left", rects)
    alone = pose_for_keys(rig, rects, {"index": "t"})
    flowing = target_pose(rig, rects, [{"index": "t"}, {"pinky": "q"}, {"ring": "x"}])
    index = FINGERS.index("index")
    assert np.allclose(flowing.tips[index], alone.tips[index])
    pinky = FINGERS.index("pinky")
    assert not np.allclose(flowing.tips[pinky, :2], alone.tips[pinky, :2])
    assert flowing.tips[pinky, 2] > rig.home_tips[pinky, 2]  # hovering, not pressing


def test_lift_follows_fingertip_speed() -> None:
    rects = _rects()
    rig = build_rig("left", rects)
    motion = HandMotion()
    motion.snap(pose_for_keys(rig, rects, {}))
    assert np.allclose(motion.pose(10.0).tips, motion.pose(0.0).tips)
    motion.retarget(pose_for_keys(rig, rects, {"index": "t"}))
    for _ in range(3):
        motion.step(1 / 60)
    index = FINGERS.index("index")
    assert motion.pose(10.0).tips[index, 2] > motion.pose(0.0).tips[index, 2]


def test_palm_still_drifts_ahead_when_the_current_key_is_a_stretch() -> None:
    rects = _rects()
    rig = build_rig("left", rects)
    alone = pose_for_keys(rig, rects, {"pinky": "q"})
    flowing = target_pose(rig, rects, [{"pinky": "q"}, {"index": "t"}, {"index": "b"}])
    assert np.isfinite(flowing.tips).all()
    assert not np.allclose(flowing.palm_shift, alone.palm_shift)
