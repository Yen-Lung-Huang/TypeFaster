from __future__ import annotations

from typefaster.core.adaptive.corpus import Group
from typefaster.core.adaptive.generator import Prompt
from typefaster.core.adaptive.session import HARD_STOP_SECONDS
from typefaster.core.adaptive.stats import MIN_SAMPLES
from typefaster.gui.practice import PracticeController, sid_label


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def _controller(tmp_path=None, **kwargs):
    clock = Clock()
    path = tmp_path / "profile.json" if tmp_path else None
    controller = PracticeController(
        path, clock=clock, now_iso=lambda: "2026-12-19T10:00:00", **kwargs
    )
    return controller, clock


def _type_correctly(controller, clock, seconds: float) -> None:
    end = clock.now + seconds
    while clock.now < end and controller.session.summary is None:
        clock.now += 0.25
        guide = controller.session.current_guide
        controller.press(controller.session.current_target, guide.shift_key_id)


def test_wrong_key_hint_names_both_keys_and_the_finger() -> None:
    controller, _ = _controller()
    target = controller.session.current_target
    wrong = "j" if target != "j" else "f"
    hint = controller.error_hint(controller.press(wrong, None))
    assert hint.startswith(f"按到 {wrong}，應該是 {sid_label(target)}（")
    assert hint.endswith("）")
    assert any(hand in hint for hand in ("左手", "右手", "拇指"))


def test_correct_key_has_no_hint_and_wrong_shift_names_the_other_hand() -> None:
    controller, _ = _controller()
    keystroke = controller.press(controller.session.current_target, None)
    assert controller.error_hint(keystroke) == ""
    session = controller.session
    session.prompt, session.position = Prompt("word", ("A",), (Group("A", 0, 1),)), 0
    assert controller.error_hint(controller.press("A", "left_shift")) == (
        "請改用右手的 Shift"
    )


def test_finished_round_is_recorded_and_saved(tmp_path) -> None:
    controller, clock = _controller(tmp_path)
    _type_correctly(controller, clock, 90.0)
    assert controller.session.summary is not None
    assert len(controller.history()) == 1 and controller.save_failed is False
    again, _ = _controller(tmp_path)
    assert len(again.history()) == 1
    assert again.history()[0]["when"] == "2026-12-19T10:00:00"


def test_abandoned_round_is_closed_by_tick() -> None:
    controller, clock = _controller()
    controller.press(controller.session.current_target, None)
    clock.now = HARD_STOP_SECONDS + 1
    assert controller.tick() is not None and len(controller.history()) == 1


def test_switching_content_mid_round_discards_it() -> None:
    controller, clock = _controller()
    controller.press(controller.session.current_target, None)
    clock.now = 20.0
    controller.set_screen("zhuyin")
    assert controller.content_id == "zhuyin"
    assert controller.status().remaining == 60.0
    controller.set_screen("english")
    assert controller.status().remaining == 60.0 and controller.profile.rounds == []


def test_shortcuts_screen_keeps_the_last_adaptive_content() -> None:
    controller, _ = _controller()
    controller.set_screen("code")
    controller.set_screen("shortcuts")
    assert controller.screen == "shortcuts" and controller.content_id == "code"


def test_pause_freezes_the_clock() -> None:
    controller, clock = _controller()
    controller.press(controller.session.current_target, None)
    clock.now = 10.0
    controller.pause()
    clock.now = 300.0
    assert controller.status().remaining == 50.0
    controller.resume()
    clock.now = 305.0
    assert controller.status().remaining == 45.0


def test_settings_survive_a_restart_and_bad_values_fall_back(tmp_path) -> None:
    controller, _ = _controller(tmp_path)
    controller.set_screen("zhuyin")
    controller.set_labels("both")
    controller.set_hands("auto")
    controller.set_dark(True)
    again, _ = _controller(tmp_path)
    assert (again.screen, again.labels, again.hands, again.dark) == (
        "zhuyin",
        "both",
        "auto",
        True,
    )
    again.profile.settings.update(screen="klingon", hands=7)
    again.save()
    third, _ = _controller(tmp_path)
    assert (third.screen, third.hands) == ("english", "on")


def test_auto_guidance_hides_for_mastered_keys_until_a_mistake() -> None:
    controller, _ = _controller()
    controller.set_hands("auto")
    assert controller.guidance_visible() is True  # nothing mastered yet
    for sid in controller.session.progress.unlocked():
        for _ in range(MIN_SAMPLES):
            controller.session.stats.record(sid, True, 200.0)
    while controller.session.current_target == " ":
        controller.press(" ", None)
    assert controller.guidance_visible() is False
    controller.press("1", None)  # a mistake brings it back
    assert controller.guidance_visible() is True
    controller.set_hands("off")
    assert controller.guidance_visible() is False


def test_unwritable_profile_is_reported_not_raised(tmp_path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    controller = PracticeController(blocker / "profile.json", clock=Clock())
    controller.set_dark(True)
    assert controller.save_failed is True and controller.dark is True


def test_recovered_profile_is_flagged(tmp_path) -> None:
    (tmp_path / "profile.json").write_text("{broken", encoding="utf-8")
    controller, _ = _controller(tmp_path)
    assert controller.recovered is True


def test_key_accuracy_is_per_key_and_needs_five_samples() -> None:
    controller, _ = _controller()
    stats = controller.session.stats
    for _ in range(5):
        stats.record("a", True, 200.0)
        stats.record("s", False, None)
    stats.record("d", True, 200.0)
    assert controller.key_accuracy() == {"a": 1.0, "s": 0.0}


def test_a_later_successful_save_clears_the_failure(tmp_path, monkeypatch) -> None:
    from typefaster.gui import practice

    controller, _ = _controller(tmp_path)
    real = practice.save_profile
    monkeypatch.setattr(practice, "save_profile", lambda *args: False)
    controller.set_dark(True)
    assert controller.save_failed is True
    monkeypatch.setattr(practice, "save_profile", real)
    controller.set_dark(False)
    assert controller.save_failed is False


def test_key_accuracy_skips_keys_the_keyboard_does_not_have() -> None:
    controller, _ = _controller()
    for _ in range(6):
        controller.session.stats.record("é", True, 100.0)
        controller.session.stats.record("a", True, 100.0)
    assert controller.key_accuracy() == {"a": 1.0}


def test_local_calendar_day_reaches_stats_and_generation(monkeypatch) -> None:
    from datetime import date

    from typefaster.core.adaptive import session

    original = session.next_prompt
    days = []

    def capture(*args, **kwargs):
        days.append(kwargs.get("day"))
        return original(*args, **kwargs)

    monkeypatch.setattr(session, "next_prompt", capture)
    controller, _ = _controller()
    target = controller.session.current_target
    controller.press(target, None)
    day = date(2026, 12, 19).toordinal()
    assert days[0] == day
    assert controller.session.stats.due(target, day) == 0
    assert controller.session.stats.due(target, day + 1) == 1
