"""Loader for the rigged hand meshes in ``assets/hands``.

The models are the ``generic-hand`` assets of the WebXR Input Profiles project
(MIT licence, see ``assets/hands/LICENSE.md``): one skinned mesh per hand with
the 25 joints of the WebXR Hand Input specification.  Everything is converted
to a hand frame in millimetres, measured from the wrist joint:

``(toward the thumb, toward the fingertips, out of the back of the hand)``
"""

from __future__ import annotations

import json
import struct
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

FINGERS = ("pinky", "ring", "middle", "index", "thumb")
_ASSETS = Path(__file__).resolve().parent / "assets" / "hands"
_COMPONENT = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
_WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
# How far along a finger each joint sits, for tinting it knuckle to tip.
_ALONG = {
    "metacarpal": 0.0,
    "phalanx-proximal": 0.25,
    "phalanx-intermediate": 0.75,
    "phalanx-distal": 1.0,
    "tip": 1.0,
}
_THUMB_ALONG = {**_ALONG, "phalanx-proximal": 0.4}


def joint_names(finger: str) -> tuple[str, str, str, str]:
    """The four joints an inverse-kinematics chain drives, base to fingertip."""

    if finger == "thumb":
        return (
            "thumb-metacarpal",
            "thumb-phalanx-proximal",
            "thumb-phalanx-distal",
            "thumb-tip",
        )
    return (
        f"{finger}-finger-phalanx-proximal",
        f"{finger}-finger-phalanx-intermediate",
        f"{finger}-finger-phalanx-distal",
        f"{finger}-finger-tip",
    )


@dataclass(frozen=True)
class HandMesh:
    vertices: np.ndarray  # (n, 3) millimetres, hand frame
    faces: np.ndarray  # (f, 3) vertex indices
    bones: np.ndarray  # (n, 4) joint index of each influence
    weights: np.ndarray  # (n, 4)
    joints: dict[str, int]
    joint_positions: np.ndarray  # (25, 3) millimetres, hand frame
    joint_backs: np.ndarray  # (25, 3) unit vector out of the back of each joint
    finger_share: np.ndarray  # (n, 5) 0 at the knuckle .. 1 at the fingertip


@lru_cache(maxsize=2)
def load_hand_mesh(hand: str) -> HandMesh:
    if hand not in ("left", "right"):
        raise ValueError(f"unsupported hand: {hand}")
    data = (_ASSETS / f"{hand}.glb").read_bytes()
    magic, version, _ = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF" or version != 2:
        raise ValueError(f"not a glTF 2 binary: {hand}.glb")
    json_length = struct.unpack_from("<I", data, 12)[0]
    document = json.loads(data[20 : 20 + json_length])
    binary = data[20 + json_length + 8 :]

    def accessor(index: int) -> np.ndarray:
        spec = document["accessors"][index]
        view = document["bufferViews"][spec["bufferView"]]
        kind = np.dtype(_COMPONENT[spec["componentType"]])
        width = _WIDTH[spec["type"]]
        if view.get("byteStride", kind.itemsize * width) != kind.itemsize * width:
            raise ValueError("interleaved buffers are not supported")
        offset = view.get("byteOffset", 0) + spec.get("byteOffset", 0)
        values = np.frombuffer(binary, kind, spec["count"] * width, offset)
        return values.reshape(spec["count"], width)

    primitive = document["meshes"][0]["primitives"][0]
    attributes = primitive["attributes"]
    skin = document["skins"][0]
    nodes = [document["nodes"][index] for index in skin["joints"]]
    names = [node["name"] for node in nodes]
    joints = {name: index for index, name in enumerate(names)}
    positions = np.array([node["translation"] for node in nodes], dtype=np.float64)
    rotations = np.array([_rotation(node["rotation"]) for node in nodes])

    # Hand frame from the skeleton itself, so both models land in the same one.
    wrist = positions[joints["wrist"]]
    forward = _unit(positions[joints["middle-finger-phalanx-proximal"]] - wrist)
    thumb_side = (
        positions[joints["index-finger-phalanx-proximal"]]
        - positions[joints["pinky-finger-phalanx-proximal"]]
    )
    thumb_side = _unit(thumb_side - forward * (thumb_side @ forward))
    back = np.cross(forward, thumb_side)
    if back @ (rotations[joints["wrist"]] @ np.array([0.0, 1.0, 0.0])) < 0:
        back = -back  # WebXR joints have +Y pointing out of the back of the hand
    frame = np.stack([thumb_side, forward, back])  # rows: hand axes in model space

    vertices = (accessor(attributes["POSITION"]).astype(np.float64) - wrist) @ frame.T
    bones = accessor(attributes["JOINTS_0"]).astype(np.intp)
    weights = accessor(attributes["WEIGHTS_0"]).astype(np.float64)
    weights = weights / weights.sum(axis=1, keepdims=True)

    share = np.zeros((len(vertices), len(FINGERS)))
    for column, finger in enumerate(FINGERS):
        prefix = "thumb-" if finger == "thumb" else f"{finger}-finger-"
        table = _THUMB_ALONG if finger == "thumb" else _ALONG
        along = np.zeros(len(names))
        for name, index in joints.items():
            if name.startswith(prefix):
                along[index] = table[name[len(prefix) :]]
        share[:, column] = (weights * along[bones]).sum(axis=1)

    return HandMesh(
        vertices=vertices * 1000.0,
        faces=accessor(primitive["indices"]).reshape(-1, 3).astype(np.intp),
        bones=bones,
        weights=weights,
        joints=joints,
        joint_positions=(positions - wrist) @ frame.T * 1000.0,
        joint_backs=(rotations @ np.array([0.0, 1.0, 0.0])) @ frame.T,
        finger_share=share,
    )


def _unit(vector: np.ndarray) -> np.ndarray:
    return vector / np.linalg.norm(vector)


def _rotation(quaternion: list[float]) -> np.ndarray:
    x, y, z, w = quaternion
    return np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]
    )


__all__ = ["FINGERS", "HandMesh", "joint_names", "load_hand_mesh"]
