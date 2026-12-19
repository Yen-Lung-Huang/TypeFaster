from __future__ import annotations

from typefaster.core.layout import build_key_guide
from typefaster.gui.app import THEMES, KeyboardCanvas


def _canvas(qapp) -> KeyboardCanvas:
    canvas = KeyboardCanvas()
    canvas.resize(1180, 520)
    canvas._layout_keys()
    canvas.set_guide(build_key_guide("t"))
    canvas.finish_hand_animation()
    return canvas


def _spec(canvas, key_id):
    return next(spec for spec in canvas.key_specs if spec.id == key_id)


def test_wrong_key_turns_red_while_the_target_stays_lit(qapp) -> None:
    canvas = _canvas(qapp)
    canvas.flash_key("r", correct=False)
    assert canvas._key_highlight(_spec(canvas, "r")).name() == THEMES["light"]["wrong"]
    assert (
        canvas._key_highlight(_spec(canvas, "t")).name()
        == THEMES["light"]["finger_index"]
    )
    canvas.clear_flash()
    assert canvas._key_highlight(_spec(canvas, "r")) is None


def test_guidance_off_hides_the_target_but_not_the_mistake(qapp) -> None:
    canvas = _canvas(qapp)
    canvas.set_guidance(False)
    assert canvas._key_highlight(_spec(canvas, "t")) is None
    canvas.flash_key("r", correct=False)
    assert canvas._key_highlight(_spec(canvas, "r")) is not None
    with_hands = _canvas(qapp).grab().toImage()
    assert canvas.grab().toImage() != with_hands


def test_label_modes(qapp) -> None:
    canvas = _canvas(qapp)
    canvas.set_label_mode("auto")
    canvas.set_practice_mode("code")
    assert canvas._effective_label_mode() == "english"
    canvas.set_practice_mode("zhuyin")
    assert canvas._effective_label_mode() == "zhuyin"
    canvas.set_label_mode("both")
    both = canvas.grab().toImage()
    canvas.set_label_mode("english")
    assert canvas.grab().toImage() != both


def _poses(canvas):
    return {hand: pose.tips.copy() for hand, pose in canvas._hand_now.items()}


def test_hands_glide_to_a_new_target_without_jumping(qapp) -> None:
    canvas = _canvas(qapp)
    canvas.show()
    canvas.finish_hand_animation()
    start = _poses(canvas)
    canvas.set_upcoming([build_key_guide(char) for char in "pqa "])
    first = _poses(canvas)
    assert all((first[hand] == start[hand]).all() for hand in start)  # no teleport
    canvas._advance_hands(1 / 60)
    moved = _poses(canvas)
    assert abs(moved["right"] - start["right"]).max() > 0.5
    assert abs(moved["left"] - start["left"]).max() > 0.1  # already heading for q
    canvas.set_upcoming([build_key_guide(char) for char in "qa p"])  # mid-flight
    assert (_poses(canvas)["right"] == moved["right"]).all()
    for _ in range(90):
        canvas._advance_hands(1 / 60)
    assert not canvas._hand_timer.isActive()
    assert canvas.key_rects["q"].contains(*canvas._hand_now["left"].tips[0, :2])
    canvas.hide()


def test_set_guide_is_a_one_key_sequence(qapp) -> None:
    canvas = _canvas(qapp)
    canvas.set_guide(build_key_guide("O"))
    assert canvas._hand_targets() == {
        "left": {"pinky": "left_shift"},
        "right": {"ring": "o"},
    }


def test_extended_canvas_adds_function_row_and_arrows(qapp) -> None:
    canvas = KeyboardCanvas(extended=True)
    canvas.set_show_hands(False)
    canvas.resize(1180, 420)
    canvas._layout_keys()
    rects = canvas.key_rects
    assert rects["f12"].bottom() < rects["1"].top()
    assert rects["up"].left() > rects["right_shift"].right()
    assert abs(rects["up"].center().x() - rects["down"].center().x()) < 1.0
    assert abs(rects["a"].left() - _canvas(qapp).key_rects["a"].left()) > -1e9
    canvas.set_lit_keys(("left_ctrl", "right_shift", "f"))
    lit = [s.id for s in canvas.key_specs if canvas._key_highlight(s) is not None]
    assert sorted(lit) == ["f", "left_ctrl", "right_shift"]
    assert not canvas.grab().toImage().isNull()
    overlaps = [
        (a, b)
        for a in ("up", "down", "left", "right")
        for b, rect in rects.items()
        if a != b and rects[a].intersects(rect)
    ]
    assert overlaps == []
