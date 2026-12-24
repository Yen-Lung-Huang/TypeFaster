import pytest

from typefaster.core.programmer_training import (
    ProgrammerCurriculum,
    ProgrammerTrainingSession,
    TrainingExercise,
    TrainingLesson,
    load_programmer_curriculum,
)


def _text_curriculum() -> ProgrammerCurriculum:
    return ProgrammerCurriculum(
        lessons=(
            TrainingLesson(
                id="home_row",
                title="主鍵列",
                goal="先求準確。",
                exercises=(
                    TrainingExercise("asdf jkl;", "保持手指在主鍵列。"),
                    TrainingExercise("fj fj dk sl a;", "不要低頭。"),
                    TrainingExercise("accuracy before speed", "先準確再加速。"),
                ),
            ),
        )
    )


def test_only_the_shortcut_lesson_remains() -> None:
    curriculum = load_programmer_curriculum()
    assert [lesson.id for lesson in curriculum.lessons] == ["shortcuts"]


def test_shortcut_lesson_starts_with_the_ten_basics() -> None:
    lesson = load_programmer_curriculum().lesson("shortcuts")

    assert lesson.title == "編輯器快捷鍵"
    assert lesson.minimum_accuracy == 97.0
    assert len(set(lesson.targets)) == len(lesson.targets) == 30
    assert lesson.targets[:10] == (
        "Ctrl+F",
        "Ctrl+P",
        "F12",
        "Shift+F12",
        "Ctrl+/",
        "Ctrl+Z",
        "Ctrl+Shift+F",
        "Alt+Up",
        "Alt+Down",
        "Ctrl+D",
    )


def test_text_attempts_advance_only_on_the_expected_character() -> None:
    session = ProgrammerTrainingSession(_text_curriculum())

    initial = session.snapshot()
    assert initial.lesson_id == "home_row"
    assert initial.current_target == "asdf jkl;"
    assert initial.expected_input == "a"
    assert initial.accuracy == 0.0

    wrong = session.attempt("x")
    assert wrong.correct is False
    assert wrong.expected == "a"
    assert wrong.snapshot.expected_input == "a"
    assert wrong.snapshot.typed_prefix == ""

    correct = session.attempt("a")
    assert correct.correct is True
    assert correct.snapshot.expected_input == "s"
    assert correct.snapshot.typed_prefix == "a"
    assert correct.snapshot.accuracy == 50.0
    assert "放慢" in correct.snapshot.coaching


def test_lesson_passes_on_accuracy_not_typing_speed() -> None:
    session = ProgrammerTrainingSession(_text_curriculum())
    session.attempt("x")

    while not session.snapshot().lesson_completed:
        expected = session.snapshot().expected_input
        assert expected is not None
        session.attempt(expected)

    completed = session.snapshot()
    assert completed.accuracy >= completed.minimum_accuracy
    assert completed.lesson_passed is True
    assert "WPM" not in completed.coaching


def test_shortcut_lesson_accepts_canonicalized_chords() -> None:
    session = ProgrammerTrainingSession()

    wrong = session.attempt("ctrl+g")
    assert wrong.correct is False
    assert wrong.snapshot.expected_input == "Ctrl+F"

    correct = session.attempt("control+f")
    assert correct.correct is True
    assert correct.submitted == "Ctrl+F"
    assert correct.snapshot.expected_input == "Ctrl+P"
    assert correct.snapshot.exercise_index == 1


def test_attempt_rejects_text_chunks_and_unknown_lessons() -> None:
    session = ProgrammerTrainingSession(_text_curriculum())

    with pytest.raises(ValueError, match="one character"):
        session.attempt("ab")
    with pytest.raises(ValueError, match="unknown programmer lesson"):
        session.select_lesson("missing")
