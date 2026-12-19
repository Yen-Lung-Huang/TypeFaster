"""Articulated hand guide drawn like the Meta Quest hand-tracking hands.

Each hand is a real skinned 3D hand model (see :mod:`typefaster.gui.hand_mesh`).
Fingertips are placed on keys by inverse kinematics, the solved joints pose the
mesh, and its top-down view is painted the way the headset shows tracked
hands: a dark grey, slightly transparent fill that lightens where the surface
turns away, a thin light-grey outline, and a fade-out at the wrist.  It is an
instructional overlay, not camera hand tracking.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage

from typefaster.gui.hand_mesh import FINGERS, joint_names, load_hand_mesh

HOME_KEYS: dict[str, dict[str, str]] = {
    "left": {"pinky": "a", "ring": "s", "middle": "d", "index": "f", "thumb": "space"},
    "right": {
        "pinky": "semicolon",
        "ring": "l",
        "middle": "k",
        "index": "j",
        "thumb": "space",
    },
}

KEY_PITCH_MM = 19.05
_YAW = math.radians(11.0)
_HOME_REACH_MM = 52.0  # top-view distance from the middle knuckle to its home key
_KNUCKLE_Z_MM = 30.0  # height of the middle knuckle joint above the key tops
_PRESS_MM = 1.6
_HOVER_MM = 5.0
HOVER_MM = _HOVER_MM
_THUMB_REST_MM = (50.0, 98.0)
# Height of the fingertip joint when the pad rests on a key.
_PAD_MM = {"pinky": 5.6, "ring": 6.2, "middle": 6.5, "index": 6.4, "thumb": 7.8}
_SUPERSAMPLE = 2


def _anatomy() -> tuple[dict[str, tuple[float, float, float]], dict[str, tuple]]:
    """Chain roots and bone lengths (millimetres) measured from the hand model."""

    mesh = load_hand_mesh("left")
    level = mesh.joint_positions[mesh.joints[joint_names("middle")[0]], 2]
    roots, bones = {}, {}
    for finger in FINGERS:
        chain = mesh.joint_positions[[mesh.joints[n] for n in joint_names(finger)]]
        roots[finger] = (chain[0, 0], chain[0, 1], chain[0, 2] - level)
        bones[finger] = tuple(np.linalg.norm(np.diff(chain, axis=0), axis=1))
    return roots, bones


# Knuckle positions in the hand frame (toward thumb, toward fingertips, up
# relative to the middle knuckle); the thumb's entry is its base joint.
_MCP_MM, _BONES_MM = _anatomy()


@dataclass(frozen=True)
class HandRig:
    """Where one hand rests on the current keyboard layout (logical pixels)."""

    hand: str
    scale: float  # pixels per millimetre
    origin: np.ndarray  # wrist centre, shape (2,)
    forward: np.ndarray
    lateral: np.ndarray  # toward the thumb
    home_tips: np.ndarray  # shape (5, 3): x, y, height above the key tops
    thumb_span: tuple[float, float]


@dataclass(frozen=True)
class HandPose:
    palm_shift: np.ndarray  # shape (2,)
    tips: np.ndarray  # shape (5, 3)

    def blend(self, other: HandPose, t: float, lift: float = 0.0) -> HandPose:
        """Interpolate toward ``other``; ``lift`` raises travelling fingertips."""

        tips = self.tips + (other.tips - self.tips) * t
        if lift:
            travel = np.hypot(*(other.tips[:, :2] - self.tips[:, :2]).T)
            tips[:, 2] += lift * math.sin(math.pi * t) * np.minimum(1.0, travel / 20.0)
        shift = self.palm_shift + (other.palm_shift - self.palm_shift) * t
        return HandPose(shift, tips)


@dataclass(frozen=True)
class HandSkeleton:
    hand: str
    joints: Mapping[str, np.ndarray]  # finger -> (4, 3) chain root..fingertip
    vertices: np.ndarray  # (n, 3) posed mesh: x, y, height (logical pixels)
    wrist: np.ndarray  # (2,) wrist joint
    back: np.ndarray  # (2,) unit vector from the wrist toward the elbow
    scale: float  # pixels per millimetre


@dataclass(frozen=True)
class GhostStyle:
    fill: QColor
    outline: QColor
    glow: QColor
    fill_alpha: float = 0.46
    glow_alpha: float = 0.26  # strength of the halo outside the edge; 0 = none


def build_rig(hand: str, key_rects: Mapping[str, QRectF]) -> HandRig:
    if hand not in HOME_KEYS:
        raise ValueError(f"unsupported hand: {hand}")
    home = HOME_KEYS[hand]
    missing = sorted(set(home.values()) - set(key_rects))
    if missing:
        raise ValueError(f"unknown home key: {missing[0]}")

    mirror = 1.0 if hand == "left" else -1.0
    first, second = ("a", "s") if hand == "left" else ("l", "semicolon")
    pitch = key_rects[second].center().x() - key_rects[first].center().x()
    scale = pitch / KEY_PITCH_MM
    forward = np.array([mirror * math.sin(_YAW), -math.cos(_YAW)])
    lateral = np.array([mirror * math.cos(_YAW), math.sin(_YAW)])

    middle_tip = _key_point(key_rects[home["middle"]])
    mcp = _MCP_MM["middle"]
    origin = (
        middle_tip
        - forward * (_HOME_REACH_MM + mcp[1]) * scale
        - lateral * mcp[0] * scale
    )

    space = key_rects["space"]
    inset = _PAD_MM["thumb"] * scale
    # Each thumb keeps to its own side of the line between the two hands
    # (which is not the middle of the space bar).
    left_index = key_rects[HOME_KEYS["left"]["index"]].center().x()
    right_index = key_rects[HOME_KEYS["right"]["index"]].center().x()
    middle = (left_index + right_index) / 2
    if hand == "left":
        thumb_span = (space.left() + inset, middle - inset * 0.9)
    else:
        thumb_span = (middle + inset * 0.9, space.right() - inset)
    tips = np.zeros((5, 3))
    for index, finger in enumerate(FINGERS):
        tip_height = _PAD_MM[finger] * scale
        if finger == "thumb":
            rest = (
                origin
                + (lateral * _THUMB_REST_MM[0] + forward * _THUMB_REST_MM[1]) * scale
            )
            x = min(max(rest[0], thumb_span[0]), thumb_span[1])
            tips[index] = (x, space.center().y() + space.height() * 0.16, tip_height)
        else:
            tips[index] = (*_key_point(key_rects[home[finger]]), tip_height)
    return HandRig(hand, scale, origin, forward, lateral, tips, thumb_span)


def rest_pose(rig: HandRig) -> HandPose:
    return HandPose(np.zeros(2), rig.home_tips.copy())


def pose_for_keys(
    rig: HandRig,
    key_rects: Mapping[str, QRectF],
    active: Mapping[str, str],
) -> HandPose:
    """Pose with each ``active`` finger pressing its key; the rest stay relaxed."""

    unknown = set(active) - set(FINGERS)
    if unknown:
        raise ValueError(f"unknown finger: {min(unknown)}")
    missing = sorted(set(active.values()) - set(key_rects))
    if missing:
        raise ValueError(f"unknown target key: {missing[0]}")

    tips = rig.home_tips.copy()
    shift = np.zeros(2)
    press = _PRESS_MM * rig.scale
    for finger, key_id in active.items():
        index = FINGERS.index(finger)
        if finger == "thumb":
            tips[index, 2] -= press
            continue
        target = _key_point(key_rects[key_id])
        delta = target - rig.home_tips[index, :2]
        shift = delta * _palm_follow(rig, finger, target, delta)
        reach = float(np.hypot(*delta)) / (KEY_PITCH_MM * rig.scale)
        relaxed = min(1.0, reach)
        for other, name in enumerate(FINGERS):
            if name in active:
                continue
            # The thumb is carried along with the palm (it leaves the space
            # bar on a long reach); the other fingers trail behind a little.
            follow = 1.0 if name == "thumb" else 0.55
            tips[other, :2] += shift * follow
            tips[other, 2] += (
                _HOVER_MM * rig.scale * relaxed * (0.4 if name == "thumb" else 1.0)
            )
        tips[index, :2] = target
        tips[index, 2] = rig.home_tips[index, 2] - press
    return HandPose(shift, tips)


def solve_hand(rig: HandRig, pose: HandPose) -> HandSkeleton:
    """Inverse kinematics, then the hand model skinned to the solved joints."""

    mesh = load_hand_mesh(rig.hand)
    s = rig.scale
    origin = rig.origin + pose.palm_shift
    level = (
        _MCP_MM["middle"][2]
        + mesh.joint_positions[mesh.joints[joint_names("middle")[0]], 2]
    )
    # Hand frame (millimetres) -> canvas (logical pixels, height last).
    basis = np.array(
        [
            [rig.lateral[0] * s, rig.lateral[1] * s, 0.0],
            [rig.forward[0] * s, rig.forward[1] * s, 0.0],
            [0.0, 0.0, s],
        ]
    )
    offset = np.array([origin[0], origin[1], (_KNUCKLE_Z_MM - level) * s])
    rest_joints = mesh.joint_positions @ basis + offset
    rest_backs = mesh.joint_backs @ (basis / s)

    turns = np.tile(np.eye(3), (len(rest_joints), 1, 1))
    places = rest_joints.copy()
    joints: dict[str, np.ndarray] = {}
    for index, finger in enumerate(FINGERS):
        ids = [mesh.joints[name] for name in joint_names(finger)]
        thumb = finger == "thumb"
        chain = _solve_chain(
            rest_joints[ids[0]],
            pose.tips[index],
            tuple(length * s for length in _BONES_MM[finger]),
            couple=0.45 if thumb else 0.65,
            max_flex=math.radians(62.0 if thumb else 100.0),
        )
        joints[finger] = chain
        # Carry the finger's bending plane over with the smallest rotation
        # that takes its resting direction to the solved one, then turn each
        # bone within that plane.
        rest_run = _unit(rest_joints[ids[3]] - rest_joints[ids[0]])
        swing = _rotation_between(rest_run, _unit(chain[3] - chain[0]))
        rest_axis = _unit(_cross(rest_run, rest_backs[ids[1]]))
        axis = swing @ rest_axis
        for link, joint in enumerate(ids):
            bone = min(link, 2)
            before = _bone_frame(
                rest_joints[ids[bone + 1]] - rest_joints[ids[bone]], rest_axis
            )
            after = _bone_frame(chain[bone + 1] - chain[bone], axis)
            turns[joint] = after @ before.T
            places[joint] = chain[link]

    shifts = places - np.einsum("jab,jb->ja", turns, rest_joints)
    rest_vertices = mesh.vertices @ basis + offset
    vertices = np.zeros_like(rest_vertices)
    for slot in range(mesh.bones.shape[1]):
        joint = mesh.bones[:, slot]
        moved = np.einsum("nab,nb->na", turns[joint], rest_vertices) + shifts[joint]
        vertices += moved * mesh.weights[:, slot, None]

    return HandSkeleton(
        rig.hand,
        joints,
        vertices,
        rest_joints[mesh.joints["wrist"], :2],
        -rig.forward,
        s,
    )


def render_ghost(
    skeleton: HandSkeleton,
    size: tuple[float, float],
    dpr: float,
    style: GhostStyle,
    highlights: Mapping[str, QColor] | None = None,
    quality: float = 1.0,
) -> tuple[QImage, QRectF] | None:
    """Rasterise one hand into a premultiplied image and the logical rect it fills.

    The posed mesh is drawn back to front with every triangle carrying how
    squarely it faces the viewer, its height, and how much highlight it takes;
    those three maps are then composed into the headset-style look.
    ``quality`` below 1 renders fewer pixels for frames that are still moving.
    """

    dpr = dpr * quality
    highlights = highlights or {}
    mesh = load_hand_mesh(skeleton.hand)
    vertices = skeleton.vertices
    px = skeleton.scale * dpr  # device pixels per millimetre

    pad = 6.0 * skeleton.scale + 2.0
    low = vertices.min(axis=0)
    high = vertices.max(axis=0)
    x0 = max(0.0, float(low[0]) - pad)
    y0 = max(0.0, float(low[1]) - pad)
    x1 = min(size[0], float(high[0]) + pad)
    y1 = min(size[1], float(high[1]) + pad)
    width = math.ceil((x1 - x0) * dpr)
    height = math.ceil((y1 - y0) * dpr)
    if width < 8 or height < 8:
        return None

    tinted_fingers = bool(highlights)
    haloed = tinted_fingers or style.glow_alpha > 0.0
    soften = max(1, round(px * 1.2))
    line = max(1, round(0.45 * px))
    # Without a halo nothing is drawn further from the mesh than the blurs
    # reach, so only that window of the image is worked on.
    left, upper, cols, rows = 0, 0, width, height
    if not haloed:
        reach = soften + line + 3
        left = max(0, math.floor((float(low[0]) - x0) * dpr) - reach)
        upper = max(0, math.floor((float(low[1]) - y0) * dpr) - reach)
        cols = min(width, math.ceil((float(high[0]) - x0) * dpr) + reach) - left
        rows = min(height, math.ceil((float(high[1]) - y0) * dpr) + reach) - upper
        if cols < 3 or rows < 3:
            return None

    # --- mesh pass -------------------------------------------------------
    fine = dpr * _SUPERSAMPLE
    points = (vertices - np.array([x0, y0, 0.0])) * fine
    points[:, 0] -= left * _SUPERSAMPLE
    points[:, 1] -= upper * _SUPERSAMPLE
    corners = points[mesh.faces]  # (f, 3, 3)
    normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    centres = corners.mean(axis=1)
    if (normals[:, 2] * (centres[:, 2] - centres[:, 2].mean())).sum() < 0:
        normals = -normals  # make them point out of the surface
    used, face_of, starts = _vertex_fans(skeleton.hand)
    smooth = np.zeros_like(points)
    smooth[used] = np.add.reduceat(normals[face_of], starts, axis=0)
    facing = smooth[:, 2] / np.maximum(np.linalg.norm(smooth, axis=1), 1e-9)

    top = max(1e-6, float(points[:, 2].max()))
    visible = np.flatnonzero(normals[:, 2] > 0)
    order = visible[np.argsort(centres[visible, 2])]
    drawn = mesh.faces[order]

    # One row per drawn face (row 0 = nothing): highlight share, height,
    # facing, coverage -- each 0..255.
    shades = np.zeros((len(order) + 1, 4), dtype=np.uint8)
    shades[1:, 1] = np.clip(centres[order, 2] / top, 0.0, 1.0) * 255.0
    shades[1:, 2] = np.clip(facing[drawn].mean(axis=1), 0.0, 1.0) * 255.0
    shades[1:, 3] = 255
    # Which finger each drawn face belongs to (0 = palm), so that fingers
    # lying side by side can still be told apart.
    owner = mesh.finger_share[drawn].mean(axis=1)
    parts = np.zeros(len(order) + 1, dtype=np.int8)
    parts[1:] = np.where(owner.max(axis=1) > 0.22, owner.argmax(axis=1) + 1, 0)
    tints = list(highlights.values())
    lead = None
    if tinted_fingers:
        share = np.zeros(len(points))
        lead = np.zeros(len(points), dtype=np.intp)
        for index, finger in enumerate(highlights):
            column = mesh.finger_share[:, FINGERS.index(finger)]
            np.copyto(lead, index, where=column > share)
            np.maximum(share, column, out=share)
        shades[1:, 0] = share[drawn].mean(axis=1) * 255.0

    front = _rasterise(corners[order, :, :2], cols * _SUPERSAMPLE, rows * _SUPERSAMPLE)
    # Every pixel averages its samples; all but those on an edge between
    # faces see one face, so one lookup does for them.
    shape = (rows, cols)
    quads = front.reshape(rows, _SUPERSAMPLE, cols, _SUPERSAMPLE)
    quads = [quads[:, dy, :, dx] for dy, dx in np.ndindex(2 * (_SUPERSAMPLE,))]
    spot = _borrow("spot", shape, np.intp)
    np.copyto(spot, quads[0])
    mixed = quads[0] != quads[1]
    for quad in quads[2:]:
        mixed |= quads[0] != quad
    mixed = np.nonzero(mixed)
    samples = [quad[mixed] for quad in quads]

    def plane(name: str, table: np.ndarray) -> np.ndarray:
        """One value per drawn face spread over the pixels as float32."""

        table = table.astype(np.float32)
        out = _borrow(name, shape + table.shape[1:])
        table.take(spot, axis=0, out=out, mode="clip")
        blend = table.take(samples[0], axis=0)
        for sample in samples[1:]:
            blend += table.take(sample, axis=0)
        blend *= 1.0 / len(samples)
        out[mixed] = blend
        return out

    # Round the low-polygon silhouette: blur the coverage, then re-sharpen.
    # The triangles are flat; a small blur turns them back into skin.
    round_off = max(1, round(px * 0.8))
    solid = plane("solid", shades[:, 3])
    _smooth(solid, 1)
    thin = _borrow("thin", shape)
    np.maximum(solid, 1e-3, out=thin)
    _smooth(solid, round_off - 1)
    cover = _borrow("cover", shape)
    np.multiply(solid, 3.0 / 255.0, out=cover)
    cover -= 1.0
    np.clip(cover, 0.0, 1.0, out=cover)
    _smooth(solid, soften - round_off)
    share_map = None
    if tinted_fingers:
        wide = soften * 2
        spread = _blur(solid, wide - soften)
        share_map = plane("share", shades[:, 0])
        _smooth(share_map, wide)
        share_map /= np.maximum(spread, 1e-3)
        share_map = np.clip(share_map * 1.25, 0.0, 1.0) * cover
    np.maximum(solid, 1e-3, out=solid)
    turn = plane("turn", shades[:, 2])  # how squarely the skin faces the viewer
    _smooth(turn, soften)
    turn /= solid
    lift = plane("lift", shades[:, 1])  # height: logical pixels x dpr
    _smooth(lift, 1)
    lift /= thin
    lift *= top / fine

    # --- composition -----------------------------------------------------
    around = [
        _shift(rows, cols, dx, dy)
        for dx, dy in ((line, 0), (-line, 0), (0, line), (0, -line))
    ]
    stroke = _borrow("stroke", shape)
    np.copyto(stroke, cover)
    for here, there in around:
        np.minimum(stroke[here], cover[there], out=stroke[here])
    stroke[:line] = 0.0  # nothing lies beyond the edges
    stroke[-line:] = 0.0
    stroke[:, :line] = 0.0
    stroke[:, -line:] = 0.0
    _smooth(stroke, 1)
    stroke *= cover
    np.subtract(cover, stroke, out=stroke)
    # A finger passing over the hand keeps its edge: a step in height.
    lifted = thin
    lifted.fill(1e6)
    np.copyto(lifted, lift, where=cover > 0.5)
    step, spare = solid, lift
    step.fill(0.0)
    # Two fingers that overlap or touch keep a line between them even when
    # they are at the same height. Use a stable tie-breaker so small
    # changes in depth cannot flip the line from side to side.
    part = _borrow("part", shape, np.int8)
    parts.take(spot, out=part, mode="clip")
    seam = _borrow("seam", shape, np.bool_)
    seam.fill(False)
    for here, there in around:
        np.subtract(lifted[here], lifted[there], out=spare[here])
        np.maximum(step[here], spare[here], out=step[here])
        mine, other = part[here], part[there]
        seam[here] |= (mine > other) & (other > 0)
    step *= 1.0 / px
    step -= 6.0
    np.clip(step, 0.0, 1.0, out=step)
    if step.any():
        step *= cover
        _smooth(step, 1)
        step *= 0.8
        np.maximum(stroke, step, out=stroke)
    if seam.any():
        np.copyto(step, seam)
        step *= cover
        _smooth(step, 2)
        step *= 1.35
        np.minimum(step, 0.8, out=step)
        np.maximum(stroke, step, out=stroke)

    # "Fresnel" fill: lighter where the skin turns away from the viewer.
    rim_light = np.subtract(0.82, turn, out=turn)
    rim_light *= 1.0 / 0.6
    np.clip(rim_light, 0.0, 1.0, out=rim_light)
    rim_light *= np.sqrt(rim_light, out=spare)  # ** 1.5
    halo = glow_tint = None
    if haloed:
        coarse = 4
        glow_passes = max(1, round(px * 0.45))
        near = _blur(cover[::coarse, ::coarse], glow_passes)
        near = _blur(_upsample(near, coarse, rows, cols), 2)
        halo = np.clip(near * 2.0, 0.0, 1.0) ** 2 * (1.0 - cover)
        if share_map is not None:
            glow_tint = _blur(share_map[::coarse, ::coarse], glow_passes)
            glow_tint = np.clip(
                _blur(_upsample(glow_tint, coarse, rows, cols), 2) * 3.0, 0.0, 1.0
            )

    # Like the headset's hands, fade out toward the wrist and where the
    # canvas cuts the arm off.
    ys = (np.arange(upper, upper + rows, dtype=np.float32) + 0.5)[:, None]
    xs = np.arange(left, left + cols, dtype=np.float32) + 0.5
    wrist = (skeleton.wrist - np.array([x0, y0])) * dpr
    slope = 1.0 / (40.0 * px)
    back_x, back_y = float(skeleton.back[0]), float(skeleton.back[1])
    fade = _borrow("fade", shape)
    np.add(
        (xs - float(wrist[0])) * (back_x * slope),
        (ys - float(wrist[1])) * (back_y * slope) + 1.3,
        out=fade,
    )
    np.clip(fade, 0.0, 1.0, out=fade)
    np.multiply(fade, -2.0, out=spare)  # 1 - smooth step
    spare += 3.0
    spare *= fade
    spare *= fade
    np.subtract(1.0, spare, out=fade)
    if y1 >= size[1]:
        fade *= _smooth_step(np.clip((height - ys) / (26.0 * px), 0.0, 1.0))

    def color(value: QColor) -> np.ndarray:
        return np.array([value.red(), value.green(), value.blue()], dtype=np.float32)

    fill, outline = color(style.fill), color(style.outline)
    rim = fill * 0.6 + outline * 0.4

    opacity = style.outline.alphaF()
    line_w = _borrow("line", shape)
    np.multiply(stroke, fade, out=line_w)
    line_w *= opacity
    keep = stroke
    keep *= -opacity
    keep += 1.0
    body_w = _borrow("body", shape)
    np.multiply(cover, fade, out=body_w)
    body_w *= keep
    fill_alpha = style.fill_alpha
    if share_map is not None:
        fill_alpha = fill_alpha + share_map * (0.82 - fill_alpha)
    body_w *= fill_alpha
    alpha = _borrow("alpha", shape)
    np.add(line_w, body_w, out=alpha)
    halo_w = None
    if halo is not None:
        glow = style.glow_alpha
        if glow_tint is not None:
            glow = np.maximum(glow, glow_tint * 0.7)
        halo_w = halo * glow * (1.0 - cover * fill_alpha) * keep * fade
        alpha += halo_w
    alpha *= 255.0

    # premultiplied colour = sum(weight * colour)
    tinted = None
    if share_map is None:
        rim_light *= body_w
        terms = [(body_w, fill), (rim_light, rim - fill), (line_w, outline)]
        if halo_w is not None:
            terms.append((halo_w, color(style.glow)))
    else:
        plain = body_w * (1.0 - share_map * 0.9)
        terms = [
            (halo_w * (1.0 - glow_tint), color(style.glow)),
            (plain, fill),
            (plain * rim_light, rim - fill),
            (line_w * (1.0 - share_map), outline),
            (line_w * share_map * 0.55, np.full(3, 255.0, dtype=np.float32)),
        ]
        tinted = (
            halo_w * glow_tint + body_w * share_map * 0.9 + line_w * share_map * 0.45
        )
        if len(tints) > 1:  # which highlight colour each pixel takes
            swatches = np.zeros((len(order) + 1, 4), dtype=np.uint8)
            swatches[1:, :3] = np.array(
                [[tint.red(), tint.green(), tint.blue()] for tint in tints],
                dtype=np.uint8,
            )[lead[drawn[:, 0]]]
            swatches[1:, 3] = 255
            tint_map = plane("tint", swatches)
            tint_rgb = tint_map[..., :3] / np.maximum(tint_map[..., 3:4], 1e-3) * 255.0
        else:
            tint_rgb = color(tints[0])

    buffer = _borrow("image", (height, width, 4), np.uint8)
    buffer.fill(0)
    window = buffer[upper : upper + rows, left : left + cols]
    total = _borrow("total", shape)
    for channel in range(3):
        if tinted is None:
            total.fill(0.0)
        else:
            np.multiply(
                tinted,
                tint_rgb[..., channel] if tint_rgb.ndim == 3 else tint_rgb[channel],
                out=total,
            )
        for weight, tone in terms:
            if tone[channel]:
                np.multiply(weight, tone[channel], out=spare)
                total += spare
        np.maximum(total, 0.0, out=total)
        np.minimum(total, alpha, out=total)
        window[..., channel] = total
    window[..., 3] = alpha
    image = QImage(
        buffer.data,
        width,
        height,
        width * 4,
        QImage.Format.Format_RGBA8888_Premultiplied,
    ).copy()
    return image, QRectF(x0, y0, width / dpr, height / dpr)


# Work arrays kept between frames (drawing happens on the GUI thread only):
# allocating a fresh megabyte for every step costs more than filling it.
_POOL: dict[str, np.ndarray] = {}


def _borrow(name: str, shape: tuple[int, ...], dtype: type = np.float32) -> np.ndarray:
    """Uninitialised array of ``shape`` backed by the pool entry ``name``."""

    size = math.prod(shape)
    held = _POOL.get(name)
    if held is None or held.size < size or held.dtype != dtype:
        held = _POOL[name] = np.empty(size + size // 4, dtype=dtype)
    return held[:size].reshape(shape)


@lru_cache(maxsize=2)
def _vertex_fans(hand: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """For summing face values per vertex: vertices used, faces grouped by them."""

    corners = load_hand_mesh(hand).faces.ravel()
    grouped = np.argsort(corners, kind="stable")
    used, starts = np.unique(corners[grouped], return_index=True)
    return used, grouped // 3, starts


def _rasterise(triangles: np.ndarray, width: int, height: int) -> np.ndarray:
    """Paint (n, 3, 2) triangles in order; each pixel gets 1 + its last triangle.

    A pixel belongs to a triangle when its centre lies inside, with corners
    snapped to 1/64 pixel: what QPainter fills without antialiasing.  Returns
    a flat array of ``height * width``.
    """

    front = _borrow("front", (height * width,), np.int32)
    front.fill(0)
    triangles = np.floor(triangles * 64.0 + 0.5) * (1.0 / 64.0)
    by_y = np.argsort(triangles[:, :, 1], axis=1)[:, :, None]
    (ax, bx, cx), (ay, by, cy) = np.take_along_axis(triangles, by_y, axis=1).T
    first = np.clip(np.ceil(ay - 0.5), 0, height)
    count = (np.clip(np.ceil(cy - 0.5), 0, height) - first).astype(np.intp)
    np.maximum(count, 0, out=count)
    # One entry per (triangle, pixel row): where the row's centre line
    # crosses the long edge and whichever short edge is at that height.
    which = np.repeat(np.arange(len(triangles)), count)
    if not len(which):
        return front
    long_slope = (cx - ax) / np.maximum(cy - ay, 1e-12)
    head_slope = (bx - ax) / np.maximum(by - ay, 1e-12)
    tail_slope = (cx - bx) / np.maximum(cy - by, 1e-12)
    skipped = np.cumsum(count) - count - first  # entry number -> pixel row
    ax, ay, bx, by, long_slope, head_slope, tail_slope, skipped = np.stack(
        [ax, ay, bx, by, long_slope, head_slope, tail_slope, skipped]
    )[:, which]
    row = np.arange(len(which)) - skipped
    level = row + 0.5
    across = ax + (level - ay) * long_slope
    tail = level >= by
    other = ax + (level - ay) * head_slope
    np.copyto(other, bx + (level - by) * tail_slope, where=tail)
    start = np.clip(np.ceil(np.minimum(across, other) - 0.5), 0, width)
    stop = np.clip(np.ceil(np.maximum(across, other) - 0.5), 0, width)
    run = (stop - start).astype(np.intp)
    filled = np.flatnonzero(run > 0)
    if not len(filled):
        return front
    # One entry per covered pixel, still in painting order.  Both the pixel
    # and its triangle only change by a jump where a new run starts.
    run = run[filled]
    begin = (row * width + start)[filled].astype(np.intp)
    ends = np.cumsum(run)
    cells = _borrow("cells", (int(ends[-1]),), np.intp)
    cells.fill(1)
    cells[0] = begin[0]
    cells[ends[:-1]] = begin[1:] - (begin[:-1] + run[:-1] - 1)
    np.cumsum(cells, out=cells)
    painted = which[filled] + 1
    faces = _borrow("faces", (len(cells),), np.int32)
    faces.fill(0)
    faces[0] = painted[0]
    faces[ends[:-1]] = np.diff(painted)
    np.cumsum(faces, dtype=np.int32, out=faces)
    front[cells] = faces  # a pixel painted twice keeps the later triangle
    return front


def _unit(vector: np.ndarray) -> np.ndarray:
    return vector / max(1e-9, math.sqrt(float(vector @ vector)))


def _cross(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """``np.cross`` for two 3-vectors, without its per-call overhead."""

    ax, ay, az = a.tolist()
    bx, by, bz = b.tolist()
    return np.array([ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx])


def _rotation_between(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Smallest rotation taking unit vector ``a`` to unit vector ``b``."""

    cross = _cross(a, b)
    dot = float(a @ b)
    if dot < -0.9999:
        return -np.eye(3) + 2.0 * np.outer(a, a)  # half turn; never hit in practice
    skew = np.array(
        [
            [0.0, -cross[2], cross[1]],
            [cross[2], 0.0, -cross[0]],
            [-cross[1], cross[0], 0.0],
        ]
    )
    return np.eye(3) + skew + skew @ skew / (1.0 + dot)


def _bone_frame(direction: np.ndarray, axis: np.ndarray) -> np.ndarray:
    """Orthonormal frame (columns) along a bone, with its bending axis."""

    along = _unit(direction)
    hinge = _unit(axis - along * (axis @ along))
    return np.stack([along, hinge, _cross(along, hinge)], axis=1)


def _smooth_step(t: np.ndarray) -> np.ndarray:
    return t * t * (3.0 - 2.0 * t)


def _shift(height: int, width: int, dx: int, dy: int) -> tuple[tuple, tuple]:
    """Slices pairing each cell (first) with the one ``(dx, dy)`` before it."""

    here = (slice(max(0, dy), min(height, height + dy)),) + (
        slice(max(0, dx), min(width, width + dx)),
    )
    there = (slice(max(0, -dy), min(height, height - dy)),) + (
        slice(max(0, -dx), min(width, width - dx)),
    )
    return here, there


def _upsample(values: np.ndarray, step: int, height: int, width: int) -> np.ndarray:
    return np.repeat(np.repeat(values, step, axis=0), step, axis=1)[:height, :width]


def _blur(values: np.ndarray, passes: int) -> np.ndarray:
    out = np.array(values, dtype=np.float32, order="C")
    _smooth(out, passes)
    return out


def _smooth(out: np.ndarray, passes: int) -> None:
    """In-place 1-2-1 blur of a C-contiguous array, across then down.

    Each row keeps its two end values and each column likewise.
    """

    h, w = out.shape
    if passes <= 0 or h < 3 or w < 3:
        return
    # 1-2-1 is two neighbour sums; their division by 4 waits for the end of
    # the pass, so the kept ends are scaled up to match meanwhile.  Across,
    # the rows are summed as one long line and their ends put back after.
    flat = out.reshape(-1)
    across = _borrow("across", (flat.size - 1,))
    down = _borrow("down", (h - 1, w))
    ends = np.empty((2, h), dtype=np.float32)
    for _ in range(passes):
        np.multiply(out[:, 0], 4.0, out=ends[0])
        np.multiply(out[:, -1], 4.0, out=ends[1])
        np.add(flat[:-1], flat[1:], out=across)
        np.add(across[:-1], across[1:], out=flat[1:-1])
        out[:, 0] = ends[0]
        out[:, -1] = ends[1]
        np.add(out[:-1], out[1:], out=down)
        np.add(down[:-1], down[1:], out=out[1:-1])
        out[0] *= 4.0
        out[-1] *= 4.0
        out *= 0.0625


def _key_point(rect: QRectF) -> np.ndarray:
    return np.array([rect.center().x(), rect.center().y() + rect.height() * 0.1])


def key_point(rect: QRectF) -> np.ndarray:
    """Where a fingertip lands on a key (logical pixels)."""

    return _key_point(rect)


def within_reach(
    rig: HandRig, finger: str, target: np.ndarray, palm_shift: np.ndarray
) -> bool:
    """Whether ``finger`` can touch ``target`` with the palm moved by ``palm_shift``."""

    lat, fwd, _ = _MCP_MM[finger]
    knuckle = (
        rig.origin
        + np.asarray(palm_shift)
        + (rig.lateral * lat + rig.forward * fwd) * rig.scale
    )
    reach = float(np.hypot(*(np.asarray(target) - knuckle)))
    return reach <= _max_reach(rig, finger)


def _max_reach(rig: HandRig, finger: str) -> float:
    drop = (_KNUCKLE_Z_MM + _MCP_MM[finger][2] - _PAD_MM[finger]) * rig.scale
    full = sum(_BONES_MM[finger]) * rig.scale * 0.95
    return math.sqrt(max(1.0, full * full - drop * drop))


def _palm_follow(
    rig: HandRig, finger: str, target: np.ndarray, delta: np.ndarray
) -> float:
    """How far the palm travels with a reaching finger (0.6 unless out of reach)."""

    lat, fwd, _ = _MCP_MM[finger]
    knuckle = rig.origin + (rig.lateral * lat + rig.forward * fwd) * rig.scale
    limit = _max_reach(rig, finger)
    for follow in (0.6, 0.7, 0.8, 0.9, 1.0):
        if np.hypot(*(target - knuckle - delta * follow)) <= limit:
            return follow
    return 1.0


def _solve_chain(
    base: np.ndarray,
    tip: np.ndarray,
    bones: tuple[float, float, float],
    couple: float,
    max_flex: float,
) -> np.ndarray:
    """Three-bone finger in the vertical plane through knuckle and fingertip."""

    flat = tip[:2] - base[:2]
    distance = float(np.hypot(*flat))
    heading = flat / distance if distance > 1e-6 else np.array([0.0, -1.0])
    rise = tip[2] - base[2]

    def end(flex: float) -> tuple[float, float]:
        x = (
            bones[0]
            + bones[1] * math.cos(flex)
            + bones[2] * math.cos(flex * (1 + couple))
        )
        z = -bones[1] * math.sin(flex) - bones[2] * math.sin(flex * (1 + couple))
        return math.hypot(x, z), math.atan2(z, x)

    wanted = min(max(math.hypot(distance, rise), end(max_flex)[0]), end(0.0)[0])
    low, high = 0.0, max_flex
    for _ in range(28):
        middle = (low + high) / 2
        if end(middle)[0] > wanted:
            low = middle
        else:
            high = middle
    flex = (low + high) / 2
    pitch = math.atan2(rise, distance) - end(flex)[1]

    points = [base]
    angle = pitch
    for bone, bend in zip(bones, (0.0, flex, flex * couple), strict=True):
        angle -= bend
        previous = points[-1]
        along = bone * math.cos(angle)
        points.append(
            np.array(
                [
                    previous[0] + heading[0] * along,
                    previous[1] + heading[1] * along,
                    previous[2] + bone * math.sin(angle),
                ]
            )
        )
    return np.array(points)


__all__ = [
    "FINGERS",
    "HOME_KEYS",
    "HOVER_MM",
    "GhostStyle",
    "HandPose",
    "HandRig",
    "HandSkeleton",
    "build_rig",
    "key_point",
    "pose_for_keys",
    "render_ghost",
    "rest_pose",
    "solve_hand",
    "within_reach",
]
