"""Continuous hand motion: where the hands should be heading, and springs.

The hands are driven by the next few keys rather than a single target, so a
finger is already on its way before its key comes up and the palm drifts with
the text instead of returning to rest between keys.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

import numpy as np
from PySide6.QtCore import QRectF

from typefaster.core.layout import KeyGuide
from typefaster.gui.hand3d import (
    FINGERS,
    HOVER_MM,
    HandPose,
    HandRig,
    key_point,
    pose_for_keys,
    within_reach,
)

# Pull of the current key and of the three after it.
AHEAD_WEIGHTS = (1.0, 0.55, 0.3, 0.15)
OMEGA = 24.0  # spring natural frequency (rad/s); settles in roughly 0.2 s

_IDLE_WEIGHT = 0.5  # a step that does not use this hand anchors it only weakly
_REST_PX = 0.3
_REST_PX_PER_S = 3.0


def steps_for(guides: Sequence[KeyGuide]) -> dict[str, list[dict[str, str]]]:
    """Per hand, the ``{finger: key}`` each upcoming key asks of it."""

    steps: dict[str, list[dict[str, str]]] = {"left": [], "right": []}
    for guide in guides:
        step: dict[str, dict[str, str]] = {"left": {}, "right": {}}
        for finger_id, key_id in (
            (guide.finger_id, guide.base_key_id),
            (guide.shift_finger_id, guide.shift_key_id),
        ):
            if not finger_id or not key_id:
                continue
            hand, _, finger = finger_id.partition("_")
            for side in ("left", "right") if hand == "both" else (hand,):
                step[side][finger] = key_id
        for side, sequence in steps.items():
            sequence.append(step[side])
    return steps


def target_pose(
    rig: HandRig,
    key_rects: Mapping[str, QRectF],
    steps: Sequence[Mapping[str, str]],
) -> HandPose:
    """Where one hand should be heading given its next few steps.

    The first step is pressed exactly as ``pose_for_keys`` would; later steps
    pull their fingers part of the way and let the palm drift toward them.
    """

    steps = list(steps)[: len(AHEAD_WEIGHTS)] or [{}]
    base = pose_for_keys(rig, key_rects, steps[0])
    tips = base.tips.copy()
    claimed = set(steps[0])
    hover = HOVER_MM * rig.scale

    weight = AHEAD_WEIGHTS[0] if steps[0] else _IDLE_WEIGHT
    shift = base.palm_shift * weight
    total = weight
    for ahead, step in enumerate(steps[1:], start=1):
        weight = AHEAD_WEIGHTS[ahead]
        if not step:
            total += weight * _IDLE_WEIGHT
            continue
        shift = shift + pose_for_keys(rig, key_rects, step).palm_shift * weight
        total += weight
        for finger, key_id in step.items():
            if finger in claimed or finger == "thumb":
                continue
            claimed.add(finger)
            index = FINGERS.index(finger)
            tips[index, :2] += (key_point(key_rects[key_id]) - tips[index, :2]) * weight
            tips[index, 2] = max(
                tips[index, 2], rig.home_tips[index, 2] + hover * weight
            )
    shift = shift / total

    # The palm may only drift as far as the pressing fingers can still reach.
    pressing = [
        (finger, key_point(key_rects[key_id]))
        for finger, key_id in steps[0].items()
        if finger != "thumb"
    ]
    # (A far key that is a stretch even from the plain pose is left alone.)
    pressing = [
        (finger, point)
        for finger, point in pressing
        if within_reach(rig, finger, point, base.palm_shift)
    ]
    for share in (1.0, 0.75, 0.5, 0.25, 0.0):
        palm = base.palm_shift + (shift - base.palm_shift) * share
        if all(within_reach(rig, finger, point, palm) for finger, point in pressing):
            break
    drift = palm - base.palm_shift
    for index, finger in enumerate(FINGERS):
        if finger not in claimed:
            tips[index, :2] += drift * (1.0 if finger == "thumb" else 0.55)
    return HandPose(palm, tips)


def spring_step(
    pos: np.ndarray,
    vel: np.ndarray,
    target: np.ndarray,
    dt: float,
    omega: float = OMEGA,
) -> tuple[np.ndarray, np.ndarray]:
    """One step of a critically damped spring (exact, stable for any ``dt``)."""

    offset = pos - target
    pull = vel + omega * offset
    decay = math.exp(-omega * dt)
    return (
        target + (offset + pull * dt) * decay,
        (vel - pull * omega * dt) * decay,
    )


class HandMotion:
    """One hand's palm and fingertips chasing a pose on springs."""

    def __init__(self) -> None:
        self._pos: np.ndarray | None = None
        self._target: np.ndarray | None = None
        self.velocity = np.zeros(17)
        self.settled = True

    def snap(self, pose: HandPose) -> None:
        self._pos = _pack(pose)
        self._target = self._pos.copy()
        self.velocity = np.zeros_like(self._pos)
        self.settled = True

    def retarget(self, pose: HandPose) -> None:
        """Head for ``pose`` from wherever the hand is, keeping its speed."""

        if self._pos is None:
            self.snap(pose)
            return
        self._target = _pack(pose)
        self.settled = self._at_rest()

    def finish(self) -> None:
        if self._target is not None:
            self._pos = self._target.copy()
            self.velocity = np.zeros_like(self._pos)
        self.settled = True

    def step(self, dt: float) -> bool:
        """Advance by ``dt`` seconds; ``True`` while the hand is still moving."""

        if self.settled or self._pos is None or self._target is None:
            return False
        self._pos, self.velocity = spring_step(
            self._pos, self.velocity, self._target, dt
        )
        if self._at_rest():
            self.finish()
        return not self.settled

    def pose(self, lift: float, full_speed: float = 600.0) -> HandPose:
        """The pose to draw; fast-moving fingertips are raised by up to ``lift``."""

        if self._pos is None:
            raise ValueError("the hand has no pose yet")
        tips = self._pos[2:].reshape(5, 3).copy()
        if lift:
            speed = np.hypot(*self.velocity[2:].reshape(5, 3)[:, :2].T)
            tips[:, 2] += lift * np.minimum(1.0, speed / full_speed)
        return HandPose(self._pos[:2].copy(), tips)

    @property
    def ready(self) -> bool:
        return self._pos is not None

    def _at_rest(self) -> bool:
        return bool(
            np.abs(self._pos - self._target).max() < _REST_PX
            and np.abs(self.velocity).max() < _REST_PX_PER_S
        )


def _pack(pose: HandPose) -> np.ndarray:
    return np.concatenate([pose.palm_shift, pose.tips.ravel()]).astype(float)


__all__ = [
    "AHEAD_WEIGHTS",
    "OMEGA",
    "HandMotion",
    "spring_step",
    "steps_for",
    "target_pose",
]
