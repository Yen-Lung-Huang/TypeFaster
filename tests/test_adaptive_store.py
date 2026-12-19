from __future__ import annotations

import json

from typefaster.core.adaptive import CONTENTS, RoundSummary
from typefaster.core.adaptive.store import (
    MAX_ROUNDS,
    VERSION,
    load_profile,
    record_round,
    save_profile,
)


def _summary(speed: float = 30.0) -> RoundSummary:
    return RoundSummary("english", 60.0, speed, "wpm", 0.96, 144, 150, ("f",), ())


def test_missing_file_gives_a_fresh_profile(tmp_path) -> None:
    profile = load_profile(tmp_path / "nope.json")
    assert set(profile.stats) == set(profile.progress) == set(CONTENTS)
    assert profile.rounds == [] and profile.recovered is False


def test_profile_round_trips(tmp_path) -> None:
    path = tmp_path / "deep" / "profile.json"
    profile = load_profile(path)
    profile.stats["english"].record("a", True, 210.0)
    profile.progress["zhuyin"].unlocked_count = 3
    record_round(profile, _summary(), "2026-12-19T10:00:00")
    assert save_profile(path, profile) is True
    again = load_profile(path)
    assert again.stats["english"].interval_ms("a") == 210.0
    assert again.progress["zhuyin"].unlocked_count == 3
    assert again.rounds[0]["speed"] == 30.0
    assert again.rounds[0]["when"] == "2026-12-19T10:00:00"
    assert json.loads(path.read_text(encoding="utf-8"))["version"] == VERSION


def test_corrupt_file_is_kept_aside_and_replaced(tmp_path) -> None:
    path = tmp_path / "profile.json"
    path.write_text('{"version": 1, "stats": {"engl', encoding="utf-8")
    profile = load_profile(path)
    assert profile.recovered is True and profile.rounds == []
    assert (tmp_path / "profile.json.bak").exists()


def test_other_versions_and_wrong_shapes_are_recovered(tmp_path) -> None:
    for text in ('{"version": 99}', "[]", '"hello"'):
        path = tmp_path / "profile.json"
        path.write_text(text, encoding="utf-8")
        assert load_profile(path).recovered is True


def test_out_of_range_progress_is_clamped(tmp_path) -> None:
    path = tmp_path / "profile.json"
    profile = load_profile(path)
    profile.progress["english"].unlocked_count = 10_000
    save_profile(path, profile)
    loaded = load_profile(path)
    progress = loaded.progress["english"]
    assert progress.try_unlock(loaded.stats["english"]) is None
    assert len(progress.unlocked()) == len(set(progress.unlocked()))


def test_unwritable_location_reports_failure(tmp_path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    profile = load_profile(tmp_path / "p.json")
    assert save_profile(blocker / "profile.json", profile) is False


def test_history_is_capped(tmp_path) -> None:
    profile = load_profile(tmp_path / "p.json")
    for index in range(MAX_ROUNDS + 5):
        record_round(profile, _summary(float(index)), "2026-12-19T10:00:00")
    assert len(profile.rounds) == MAX_ROUNDS and profile.rounds[0]["speed"] == 5.0


def test_settings_round_trip_and_bad_settings_are_dropped(tmp_path) -> None:
    path = tmp_path / "p.json"
    profile = load_profile(path)
    profile.settings["screen"] = "zhuyin"
    save_profile(path, profile)
    assert load_profile(path).settings == {"screen": "zhuyin"}
    data = json.loads(path.read_text(encoding="utf-8"))
    data["settings"] = [1, 2]
    path.write_text(json.dumps(data), encoding="utf-8")
    loaded = load_profile(path)
    assert loaded.settings == {} and loaded.recovered is False


def test_damaged_rounds_and_intervals_are_dropped_on_load(tmp_path) -> None:
    path = tmp_path / "p.json"
    save_profile(path, load_profile(path))
    data = json.loads(path.read_text(encoding="utf-8"))
    good = {"content": "english", "speed": 30.0}
    data["rounds"] = [
        good,
        {"content": "english", "speed": "fast"},
        {"content": "english", "speed": None},
        {"content": "english", "speed": float("nan")},
        {"content": 3, "speed": 20.0},
        {"content": "english", "speed": True},
    ]
    data["stats"]["english"] = {"a": [[True, float("nan")], [True, -5], [True, 150.0]]}
    path.write_text(json.dumps(data), encoding="utf-8")
    profile = load_profile(path)
    assert profile.rounds == [good] and profile.recovered is False
    assert profile.stats["english"].interval_ms("a") == 150.0
