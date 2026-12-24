from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

InputKind = Literal["text", "shortcut"]


@dataclass(frozen=True, slots=True)
class TrainingExercise:
    target: str
    instruction: str
    input_kind: InputKind = "text"


@dataclass(frozen=True, slots=True)
class TrainingLesson:
    id: str
    title: str
    goal: str
    exercises: tuple[TrainingExercise, ...]
    minimum_accuracy: float = 97.0

    @property
    def targets(self) -> tuple[str, ...]:
        return tuple(exercise.target for exercise in self.exercises)


@dataclass(frozen=True, slots=True)
class ProgrammerCurriculum:
    lessons: tuple[TrainingLesson, ...]

    def lesson(self, lesson_id: str) -> TrainingLesson:
        for lesson in self.lessons:
            if lesson.id == lesson_id:
                return lesson
        raise ValueError(f"unknown programmer lesson: {lesson_id}")


@dataclass(frozen=True, slots=True)
class TrainingSnapshot:
    lesson_id: str
    lesson_title: str
    lesson_goal: str
    minimum_accuracy: float
    exercise_index: int
    exercise_count: int
    input_kind: InputKind | None
    current_target: str
    expected_input: str | None
    typed_prefix: str
    remaining: str
    instruction: str
    correct_count: int
    total_count: int
    accuracy: float
    lesson_completed: bool
    lesson_passed: bool | None
    coaching: str


@dataclass(frozen=True, slots=True)
class TrainingAttempt:
    submitted: str
    expected: str
    correct: bool
    snapshot: TrainingSnapshot


class ProgrammerTrainingSession:
    """Run one accuracy-first lesson through a small, UI-independent seam."""

    def __init__(
        self,
        curriculum: ProgrammerCurriculum | None = None,
        plan: Callable[[TrainingLesson], TrainingLesson] | None = None,
        on_first_attempt: Callable[[str, bool], None] | None = None,
    ) -> None:
        """``plan`` picks what each run of a lesson asks for (all of it, in
        order, by default); ``on_first_attempt`` is told how the first answer
        to each exercise went."""

        self.curriculum = curriculum or load_programmer_curriculum()
        self._plan = plan or (lambda lesson: lesson)
        self._on_first_attempt = on_first_attempt
        self._missed_current = False
        self._lesson = self._plan(self.curriculum.lessons[0])
        self._exercise_index = 0
        self._character_index = 0
        self._correct_count = 0
        self._total_count = 0
        self._mistakes: dict[str, int] = {}

    def select_lesson(self, lesson_id: str) -> TrainingSnapshot:
        self._lesson = self._plan(self.curriculum.lesson(lesson_id))
        self._missed_current = False
        self._exercise_index = 0
        self._character_index = 0
        self._correct_count = 0
        self._total_count = 0
        self._mistakes.clear()
        return self.snapshot()

    def restart(self) -> TrainingSnapshot:
        return self.select_lesson(self._lesson.id)

    def attempt(self, submitted: str) -> TrainingAttempt:
        exercise = self._current_exercise()
        if exercise is None:
            raise RuntimeError("programmer lesson is already complete")

        if exercise.input_kind == "shortcut":
            normalized = normalize_shortcut(submitted)
            expected = exercise.target
        else:
            if len(submitted) != 1:
                raise ValueError(
                    "text training attempts must contain exactly one character"
                )
            normalized = submitted
            expected = exercise.target[self._character_index]

        correct = normalized == expected
        if self._on_first_attempt is not None and not self._missed_current:
            self._on_first_attempt(expected, correct)
        self._missed_current = not correct
        self._total_count += 1
        if correct:
            self._correct_count += 1
            if exercise.input_kind == "shortcut":
                self._advance_exercise()
            else:
                self._character_index += 1
                if self._character_index == len(exercise.target):
                    self._advance_exercise()
        else:
            self._mistakes[expected] = self._mistakes.get(expected, 0) + 1

        return TrainingAttempt(
            submitted=normalized,
            expected=expected,
            correct=correct,
            snapshot=self.snapshot(),
        )

    def snapshot(self) -> TrainingSnapshot:
        lesson = self._lesson
        exercise = self._current_exercise()
        completed = exercise is None
        accuracy = self._accuracy()
        passed = accuracy >= lesson.minimum_accuracy if completed else None
        if exercise is None:
            input_kind: InputKind | None = None
            current_target = ""
            expected_input = None
            typed_prefix = ""
            remaining = ""
            instruction = "本課已完成。"
        else:
            input_kind = exercise.input_kind
            current_target = exercise.target
            instruction = exercise.instruction
            if input_kind == "shortcut":
                expected_input = exercise.target
                typed_prefix = ""
                remaining = exercise.target
            else:
                expected_input = exercise.target[self._character_index]
                typed_prefix = exercise.target[: self._character_index]
                remaining = exercise.target[self._character_index :]

        return TrainingSnapshot(
            lesson_id=lesson.id,
            lesson_title=lesson.title,
            lesson_goal=lesson.goal,
            minimum_accuracy=lesson.minimum_accuracy,
            exercise_index=min(self._exercise_index, len(lesson.exercises)),
            exercise_count=len(lesson.exercises),
            input_kind=input_kind,
            current_target=current_target,
            expected_input=expected_input,
            typed_prefix=typed_prefix,
            remaining=remaining,
            instruction=instruction,
            correct_count=self._correct_count,
            total_count=self._total_count,
            accuracy=accuracy,
            lesson_completed=completed,
            lesson_passed=passed,
            coaching=self._coaching(completed, passed, accuracy),
        )

    def _current_exercise(self) -> TrainingExercise | None:
        if self._exercise_index >= len(self._lesson.exercises):
            return None
        return self._lesson.exercises[self._exercise_index]

    def _advance_exercise(self) -> None:
        self._exercise_index += 1
        self._character_index = 0

    def _accuracy(self) -> float:
        if self._total_count == 0:
            return 0.0
        return self._correct_count / self._total_count * 100.0

    def _coaching(self, completed: bool, passed: bool | None, accuracy: float) -> str:
        if completed:
            if passed:
                return "準確度達標。保持放鬆與穩定。"
            return (
                f"本次 {accuracy:.1f}%，尚未達到 {self._lesson.minimum_accuracy:.0f}%。"
                "放慢並重練；目標是建立正確動作，不是追求速度。"
            )
        if self._total_count == 0:
            return "先求準確，再求速度。眼睛留在螢幕上，感覺 F/J 定位凸點。"
        if accuracy < self._lesson.minimum_accuracy:
            return "準確率低於目標；請放慢、放鬆手指，確認下一鍵再按。"
        if self._mistakes:
            missed = max(self._mistakes, key=self._mistakes.get)
            return f"目前最常錯的是 {missed!r}；下一輪刻意慢練這個鍵。"
        return "節奏穩定。維持準確動作，不需要刻意加速。"


_MODIFIER_ALIASES = {
    "alt": "Alt",
    "control": "Ctrl",
    "ctrl": "Ctrl",
    "meta": "Meta",
    "shift": "Shift",
}
_MODIFIER_ORDER = ("Ctrl", "Alt", "Shift", "Meta")


def normalize_shortcut(value: str) -> str:
    parts = [part.strip() for part in value.split("+") if part.strip()]
    modifiers: set[str] = set()
    keys: list[str] = []
    for part in parts:
        modifier = _MODIFIER_ALIASES.get(part.lower())
        if modifier is not None:
            modifiers.add(modifier)
        else:
            keys.append(_canonical_key(part))
    if len(keys) != 1:
        raise ValueError("shortcut training requires exactly one non-modifier key")
    ordered = [modifier for modifier in _MODIFIER_ORDER if modifier in modifiers]
    return "+".join((*ordered, keys[0]))


def _canonical_key(value: str) -> str:
    if len(value) == 1:
        return value.upper() if value.isalpha() else value
    lowered = value.lower()
    if lowered.startswith("f") and lowered[1:].isdigit():
        return lowered.upper()
    names = {
        "down": "Down",
        "up": "Up",
        "left": "Left",
        "right": "Right",
        "enter": "Enter",
        "return": "Enter",
    }
    if lowered in names:
        return names[lowered]
    raise ValueError(f"unsupported shortcut key: {value}")


def _shortcut(target: str, instruction: str) -> TrainingExercise:
    return TrainingExercise(
        target=target, instruction=instruction, input_kind="shortcut"
    )


def load_programmer_curriculum() -> ProgrammerCurriculum:
    """Return the built-in curriculum: the editor-shortcut lesson only."""

    return ProgrammerCurriculum(
        lessons=(
            TrainingLesson(
                id="shortcuts",
                title="編輯器快捷鍵",
                goal="用導航與編輯操作減少滑鼠移動；快捷鍵的價值通常高於純 WPM。",
                exercises=(
                    _shortcut("Ctrl+F", "在目前檔案尋找文字。"),
                    _shortcut("Ctrl+P", "依檔名快速開啟檔案。"),
                    _shortcut("F12", "跳到定義。"),
                    _shortcut("Shift+F12", "尋找這個名稱的使用位置。"),
                    _shortcut("Ctrl+/", "切換目前行或選取範圍的註解。"),
                    _shortcut("Ctrl+Z", "復原上一個動作。"),
                    _shortcut("Ctrl+Shift+F", "搜尋整個專案。"),
                    _shortcut("Alt+Up", "將目前程式行向上移動。"),
                    _shortcut("Alt+Down", "將目前程式行向下移動。"),
                    _shortcut("Ctrl+D", "選取下一個相同文字。"),
                    _shortcut("Ctrl+S", "儲存檔案。"),
                    _shortcut("Ctrl+X", "剪下；沒有選取時剪下整行。"),
                    _shortcut("Ctrl+C", "複製；沒有選取時複製整行。"),
                    _shortcut("Ctrl+V", "貼上。"),
                    _shortcut("Ctrl+Y", "重做剛才復原的動作。"),
                    _shortcut("Ctrl+H", "在目前檔案取代文字。"),
                    _shortcut("Ctrl+G", "跳到指定行號。"),
                    _shortcut("Ctrl+Shift+P", "開啟命令選擇區。"),
                    _shortcut("Ctrl+Shift+K", "刪除整行。"),
                    _shortcut("Ctrl+Enter", "在下方插入新的一行。"),
                    _shortcut("Ctrl+L", "選取整行。"),
                    _shortcut("F2", "重新命名這個符號。"),
                    _shortcut("Ctrl+.", "開啟快速修正。"),
                    _shortcut("Alt+Left", "回到上一個游標位置。"),
                    _shortcut("Ctrl+Shift+O", "跳到檔案裡的某個符號。"),
                    _shortcut("Ctrl+B", "顯示或隱藏側邊欄。"),
                    _shortcut("Ctrl+`", "顯示或隱藏終端機。"),
                    _shortcut("F8", "跳到下一個錯誤或警告。"),
                    _shortcut("F5", "開始偵錯。"),
                    _shortcut("F9", "在目前行切換中斷點。"),
                ),
            ),
        )
    )


__all__ = [
    "InputKind",
    "ProgrammerCurriculum",
    "ProgrammerTrainingSession",
    "TrainingAttempt",
    "TrainingExercise",
    "TrainingLesson",
    "TrainingSnapshot",
    "load_programmer_curriculum",
    "normalize_shortcut",
]
