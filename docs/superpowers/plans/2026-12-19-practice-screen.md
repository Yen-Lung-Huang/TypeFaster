# Practice Screen Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把自適應訓練核心接上畫面：文字行、打錯回饋、狀態行、回合成績單、左上選單，並移除分頁列。

**Architecture:** 一個不含 Qt 元件的 `PracticeController` 負責時鐘、存檔、設定與提示文字，視窗只做事件轉接與顯示。三個新元件（文字行、成績單、選單）各自一個檔案，各有可單獨測試的純函式。`KeyboardCanvas` 只做小幅介面調整；手的動畫本計畫不動（第三份計畫處理）。

**Tech Stack:** Python 3.12、PySide6（`QPainter` 自繪）、pytest（offscreen）、ruff。

**Spec:** `docs/superpowers/specs/2026-12-19-adaptive-practice-ux-design.md`（本計畫實作第 5.2 節，以及 5.3 的「自動淡出」開關）

## Global Constraints

- 不新增第三方相依、不下載檔案。所有檔案 LF 換行；用 Python 改既有檔案時以 `newline=''` 讀寫。
- 未經使用者明確同意不得 `git commit`；各 Task 的 Commit 步驟在取得同意前跳過。
- 執行環境：`C:/Users/user/miniforge3/envs/typefaster/python.exe`（下稱 `$PY`），於 `D:/Code/TypeFaster` 以 `PYTHONPATH=.` 執行。GUI 測試一律 `QT_QPA_PLATFORM=offscreen`。
- 已否決、不得出現：手指上色或發光、漸層按鈕、任何會擋住文字行或鍵盤的常駐浮動元件、音效。
- 沿用現有 `THEMES` 配色鍵（`accent`、`wrong`、`correct`、`muted`、`text`、`title`、`board`、`key`、`key_border`、`finger_*`）與扁平鍵帽樣式，不新增顏色常數以外的視覺風格。
- 手的透明度維持 `fill_alpha` 淺色 0.16／深色 0.38，不得調高。
- 新增的介面文字一律繁體中文。
- 測試不得寫入真實的使用者資料目錄：`TypeFasterWindow()` 不帶路徑時不存檔，只有 `main()` 傳入真實路徑。

## Review Focus

1. 句子比視窗寬、或視窗被縮窄 → 當前字必須留在文字行可見範圍內。（Task 3）
2. 按住一個鍵不放產生的自動重複 → 不算按鍵。（Task 8）
3. 回合進行中打開選單並切換練習內容 → 舊回合直接作廢、不寫入歷史；新內容的時鐘未啟動。（Task 2）
4. 第一次練習、沒有任何歷史回合 → 成績單不顯示比較與趨勢，不得出錯。（Task 5）
5. 存檔位置無法寫入，或存檔損毀被重設 → 練習照常，畫面提示一次。（Task 2、8）

---

## 檔案結構

| 檔案 | 責任 |
|---|---|
| `typefaster/core/adaptive/session.py`、`store.py` | （修改）即時速度、設定欄位 |
| `typefaster/gui/practice.py` | `PracticeController`：時鐘、存檔、設定、提示文字、引導是否顯示 |
| `typefaster/gui/text_line.py` | 文字行元件 |
| `typefaster/gui/summary_card.py` | 回合成績單 |
| `typefaster/gui/menu_panel.py` | 左上選單與模糊背景 |
| `typefaster/gui/app.py` | （修改）`KeyboardCanvas` 介面調整、視窗重組 |
| `typefaster/core/programmer_training.py`、`typefaster/gui/programmer_panel.py` | （修改）只留快捷鍵課 |
| `tests/conftest.py` | 共用 `qapp` fixture |

---

### Task 1: 核心補兩個介面

**Files:**
- Modify: `typefaster/core/adaptive/session.py`、`typefaster/core/adaptive/store.py`
- Test: `tests/test_adaptive_session.py`、`tests/test_adaptive_store.py`（各加測試）

**Interfaces:**
- Produces:
  - `AdaptiveSession.live(now: float) -> tuple[float, float]`：`(speed, accuracy)`，公式與 `RoundSummary` 相同，以目前經過時間計算；尚未開始時為 `(0.0, 0.0)`。
  - `Profile.settings: dict`（預設 `{}`）；`save_profile` 寫入 `"settings"`，`load_profile` 讀回，不是物件時當作 `{}`。`VERSION` 維持 1。

- [ ] **Step 1: 寫失敗的測試**

```python
# tests/test_adaptive_session.py
def test_live_numbers_match_the_summary_formula() -> None:
    session = _session("as df")
    assert session.live(5.0) == (0.0, 0.0)
    session.submit("a", None, 0.0)
    session.submit("x", None, 1.0)
    session.submit("s", None, 2.0)
    speed, accuracy = session.live(30.0)
    assert abs(speed - 1 / 5 / (30.0 / 60)) < 1e-6
    assert accuracy == 0.5

# tests/test_adaptive_store.py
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
```

- [ ] **Step 2: 確認失敗** — Run: `PYTHONPATH=. $PY -m pytest tests/test_adaptive_session.py tests/test_adaptive_store.py -q`，Expected: 2 failed
- [ ] **Step 3: 實作**
- [ ] **Step 4: 確認通過** — Expected: 20 passed
- [ ] **Step 5: Commit**（需使用者同意）— `feat(adaptive): live round numbers and saved settings`

---

### Task 2: PracticeController

**Files:**
- Create: `typefaster/gui/practice.py`
- Test: `tests/test_practice_controller.py`

**Interfaces:**
- Consumes: `AdaptiveSession`、`Keystroke`、`RoundSummary`、`Profile`、`load_profile`、`save_profile`、`record_round`、`CONTENTS`、`stat_id`（核心）；`is_mastered`（`adaptive.content`）；`build_key_guide`、`ZHUYIN_MAPPING`（`core.layout`）
- Produces:
  - `SCREENS = ("english", "zhuyin", "code", "shortcuts")`、`LABEL_CHOICES = ("auto", "english", "zhuyin", "both")`、`HAND_MODES = ("on", "auto", "off")`
  - `@dataclass(frozen=True) class Status: remaining: float; speed: float; unit: str; accuracy: float`
  - `sid_label(sid: str) -> str`：`"UPPER"`→`"大寫"`、`" "`→`"空白鍵"`、其餘原樣
  - `class PracticeController`：
    - `PracticeController(profile_path: Path | None = None, clock: Callable[[], float] = time.monotonic, now_iso: Callable[[], str] = <當地時間 ISO 字串，秒精度>)`
    - 屬性 `profile: Profile`、`session: AdaptiveSession`（目前自適應內容的）、`content_id: str`（三種之一；畫面是 shortcuts 時保留上一個）、`recovered: bool`、`save_failed: bool`
    - 設定（唯讀屬性 + setter 方法，setter 立即存檔）：`screen`/`set_screen(str)`、`labels`/`set_labels(str)`、`hands`/`set_hands(str)`、`dark`/`set_dark(bool)`。預設 `"english"`、`"auto"`、`"on"`、`False`；存檔裡的值不在允許清單內時用預設值。
    - `press(text: str, held_shift: str | None) -> Keystroke | None`
    - `tick() -> RoundSummary | None`
    - `status() -> Status`
    - `pause() -> None`、`resume() -> None`
    - `next_round() -> None`
    - `error_hint(keystroke: Keystroke) -> str`
    - `guidance_visible() -> bool`
    - `key_accuracy() -> dict[str, float]`（key id → 正確率）
    - `history() -> list[dict]`（`profile.rounds` 中 `content == content_id` 者，依時間先後）
    - `save() -> bool`

行為定值：

- `profile_path is None` → 不讀不寫，`save()` 回傳 `True`。
- 每種內容的 `AdaptiveSession` 第一次用到時才建立並保留。
- `press`／`tick` 得到回合結束時：`record_round(profile, summary, now_iso())` 然後 `save()`。`save()` 失敗則 `save_failed = True`。
- `set_screen`：換到不同的自適應內容時，對離開的 session 呼叫 `next_round()`（作廢，不記錄）。換到 `"shortcuts"` 時同樣作廢目前回合。
- `error_hint`：
  - `keystroke.correct` → `""`
  - `keystroke.wrong_shift` → `"請改用左手的 Shift"` 或 `"請改用右手的 Shift"`（依該 target 的 `shift_key_id`）
  - 其餘 → `"按到 {typed}，應該是 {target}（{手}{指}）"`。`typed`、`target` 為空白時顯示 `空白鍵`；注音內容下 `typed` 以 `ZHUYIN_MAPPING.get(typed.lower(), typed)` 顯示。手：`left`→`左手`、`right`→`右手`、`both`→（空字串）。指：`pinky`→`小指`、`ring`→`無名指`、`middle`→`中指`、`index`→`食指`、`thumb`→`拇指`。
- `guidance_visible`：`hands == "on"` → `True`；`"off"` → `False`；`"auto"` → 目前 target 的 `stat_id` 未達 `is_mastered`，或目前位置已經按錯過，則 `True`，否則 `False`。「目前位置按錯過」在下一次打對時清除。
- `key_accuracy`：只含 `samples >= 5` 的 stat id；以 `build_key_guide(sid).base_key_id` 對應到鍵，同一鍵有多個 sid 時取最低；`"UPPER"` 略過。

- [ ] **Step 1: 寫失敗的測試**

```python
from __future__ import annotations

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
    return PracticeController(path, clock=clock, now_iso=lambda: "2026-12-19T10:00:00", **kwargs), clock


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
    assert hint.startswith(f"按到 {wrong}，應該是 {sid_label(target)}（") and hint.endswith("）")
    assert any(hand in hint for hand in ("左手", "右手", "拇指"))


def test_correct_key_has_no_hint_and_wrong_shift_names_the_other_hand() -> None:
    controller, _ = _controller()
    assert controller.error_hint(controller.press(controller.session.current_target, None)) == ""
    from typefaster.core.adaptive.generator import Prompt
    from typefaster.core.adaptive.corpus import Group
    controller.session.prompt, controller.session.position = Prompt("word", ("A",), (Group("A", 0, 1),)), 0
    assert controller.error_hint(controller.press("A", "left_shift")) == "請改用右手的 Shift"


def test_finished_round_is_recorded_and_saved(tmp_path) -> None:
    controller, clock = _controller(tmp_path)
    _type_correctly(controller, clock, 90.0)
    assert controller.session.summary is not None
    assert len(controller.history()) == 1 and controller.save_failed is False
    again, _ = _controller(tmp_path)
    assert len(again.history()) == 1 and again.history()[0]["when"] == "2026-12-19T10:00:00"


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
    assert controller.content_id == "zhuyin" and controller.status().remaining == 60.0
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
    controller.set_screen("zhuyin"); controller.set_labels("both")
    controller.set_hands("auto"); controller.set_dark(True)
    again, _ = _controller(tmp_path)
    assert (again.screen, again.labels, again.hands, again.dark) == ("zhuyin", "both", "auto", True)
    again.profile.settings.update(screen="klingon", hands=7)
    again.save()
    third, _ = _controller(tmp_path)
    assert (third.screen, third.hands) == ("english", "on")


def test_auto_guidance_hides_for_mastered_keys_until_a_mistake() -> None:
    controller, _ = _controller()
    controller.set_hands("auto")
    assert controller.guidance_visible() is True          # nothing mastered yet
    for sid in controller.session.progress.unlocked():
        for _ in range(MIN_SAMPLES):
            controller.session.stats.record(sid, True, 200.0)
    while controller.session.current_target == " ":
        controller.press(" ", None)
    assert controller.guidance_visible() is False
    controller.press("1", None)                            # a mistake brings it back
    assert controller.guidance_visible() is True
    controller.set_hands("off")
    assert controller.guidance_visible() is False


def test_unwritable_profile_is_reported_not_raised(tmp_path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    clock = Clock()
    controller = PracticeController(blocker / "profile.json", clock=clock)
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
```

- [ ] **Step 2: 確認失敗** — Run: `PYTHONPATH=. $PY -m pytest tests/test_practice_controller.py -q`，Expected: FAIL（ImportError）
- [ ] **Step 3: 實作 `practice.py`**（此檔不 import 任何 PySide6 模組）
- [ ] **Step 4: 確認通過** — Expected: 12 passed
- [ ] **Step 5: Commit**（需使用者同意）— `feat(gui): practice controller`

---

### Task 3: 文字行

**Files:**
- Create: `typefaster/gui/text_line.py`、`tests/conftest.py`
- Test: `tests/test_text_line.py`

**Interfaces:**
- Consumes: `Prompt`、`Group`（核心）
- Produces:
  - `tests/conftest.py`：`qapp` fixture（session scope），設定 `QT_QPA_PLATFORM=offscreen` 後回傳 `QApplication.instance() or QApplication([])`
  - `@dataclass(frozen=True) class Cell: text: str; ruby: tuple[str, ...]; ruby_done: int; state: str`，`state` 為 `"done" | "current" | "todo"`
  - `build_cells(prompt: Prompt, position: int) -> list[Cell]`
  - `class TextLine(QWidget)`：
    - `set_prompt(prompt: Prompt, position: int) -> None`
    - `set_colors(text: QColor, muted: QColor, accent: QColor, wrong: QColor) -> None`
    - `flash_error() -> None`（當前格變 `wrong` 色並左右抖動 180 毫秒，結束後自動復原）
    - `current_cell_rect() -> QRectF`（當前格在元件座標中的位置）
    - 屬性 `cells: list[Cell]`

行為定值：

- `build_cells`：一個 `Group` 的 `label` 等於其 targets 相連（英文、程式、字母組合、注音字母組合）時，該 Group 每個 target 一格，`ruby=()`；空白 target 的 `text` 為 `" "`。否則（注音詞句）整個 Group 一格：`text=label`，`ruby` 為該 Group 的 targets（一聲的空白以 `"ˉ"` 顯示），`ruby_done` 為已打對的符號數。
- 位置在格之前者 `done`、之中者 `current`、之後者 `todo`。`position` 等於 targets 長度時全部 `done`。
- 繪製：`done` 用 `muted`，`current` 用 `accent` 並加底線，`todo` 用 `text`；當前格為空白時畫一條 `accent` 色的短底線代表空白鍵。ruby 字級為主字的 45%，畫在上方，已打的符號用 `muted`、當前符號用 `accent`。主字級取元件高度的 38%（有 ruby 時 30%），上限 44pt。
- 捲動：整行寬度不超過元件時置中。超過時，當前格的中心對齊元件寬度 40% 處，但不讓行首右移超過左邊界。

- [ ] **Step 1: 寫失敗的測試**

```python
from __future__ import annotations

from PySide6.QtGui import QColor

from typefaster.core.adaptive.corpus import parse_english, parse_zhuyin
from typefaster.core.adaptive.generator import Prompt
from typefaster.gui.text_line import TextLine, build_cells


def _prompt(entry) -> Prompt:
    return Prompt(entry.kind, entry.targets, entry.groups)


def test_english_is_one_cell_per_key() -> None:
    cells = build_cells(_prompt(parse_english("go on", "sentence")), 3)
    assert [c.text for c in cells] == ["g", "o", " ", "o", "n"]
    assert [c.state for c in cells] == ["done", "done", "done", "current", "todo"]
    assert all(c.ruby == () for c in cells)


def test_zhuyin_is_one_cell_per_character_with_its_reading() -> None:
    cells = build_cells(_prompt(parse_zhuyin("媽好\tㄇㄚ ㄏㄠˇ", "word")), 4)
    assert [c.text for c in cells] == ["媽", "好"]
    assert cells[0].ruby == ("ㄇ", "ㄚ", "ˉ") and cells[0].state == "done"
    assert cells[1].ruby == ("ㄏ", "ㄠ", "ˇ") and cells[1].state == "current"
    assert cells[1].ruby_done == 1


def test_a_finished_prompt_is_all_done() -> None:
    prompt = _prompt(parse_english("go", "word"))
    assert {c.state for c in build_cells(prompt, 2)} == {"done"}


def test_current_cell_stays_visible_in_a_narrow_widget(qapp) -> None:
    line = TextLine()
    line.resize(260, 90)
    line.set_colors(QColor("#111"), QColor("#888"), QColor("#06f"), QColor("#f00"))
    prompt = _prompt(parse_english("the quick brown fox jumps over the lazy dog again and again", "sentence"))
    for position in (0, 20, len(prompt.targets) - 1):
        line.set_prompt(prompt, position)
        rect = line.current_cell_rect()
        assert 0 <= rect.left() and rect.right() <= line.width()
    assert not line.grab().toImage().isNull()


def test_short_text_is_centred_and_error_flash_recovers(qapp) -> None:
    line = TextLine()
    line.resize(900, 90)
    line.set_colors(QColor("#111"), QColor("#888"), QColor("#06f"), QColor("#f00"))
    line.set_prompt(_prompt(parse_english("as", "word")), 0)
    assert 380 < line.current_cell_rect().center().x() < 470
    line.flash_error()
    assert line.error_active is True
    line.clear_error()
    assert line.error_active is False
```

（`error_active: bool` 與 `clear_error() -> None` 一併列入 `TextLine` 的公開介面；`flash_error` 以單次計時器在 180 毫秒後呼叫 `clear_error`。）

- [ ] **Step 2: 確認失敗** — Run: `PYTHONPATH=. $PY -m pytest tests/test_text_line.py -q`，Expected: FAIL（ImportError）
- [ ] **Step 3: 實作**
- [ ] **Step 4: 確認通過** — Expected: 5 passed
- [ ] **Step 5: Commit**（需使用者同意）— `feat(gui): scrolling text line`

---

### Task 4: KeyboardCanvas 介面調整

**Files:**
- Modify: `typefaster/gui/app.py`（`KeyboardCanvas` 類別內；`TypeFasterWindow` 中呼叫舊方法處暫時同步改名，讓現有測試維持通過）
- Test: `tests/test_keyboard_canvas.py`

**Interfaces:**
- Produces（`KeyboardCanvas`）：
  - `flash_key(key_id: str | None, correct: bool) -> None`，取代 `flash_result(result)`
  - `set_label_mode(label_mode: str)` 接受 `"auto" | "english" | "zhuyin" | "both"`（取代 `"default"`）
  - `set_practice_mode(content_id: str)` 接受 `"english" | "zhuyin" | "code"`
  - `set_guidance(visible: bool) -> None`：`False` 時不畫手、目標鍵與 Shift 鍵也不亮；打錯的紅色閃爍仍照常顯示
  - 其餘方法（`set_guide`、`set_show_hands`、`set_theme`、`finish_hand_animation`、`clear_flash`）不變

行為定值：

- `"auto"`：`practice_mode == "zhuyin"` 顯示注音，否則英文。
- `"both"`：鍵帽主標籤為英文（原位置原字級），有注音的鍵在右下角加畫注音，字級為主標籤的 55%，顏色 `muted`；亮起的鍵上兩者都用該鍵的對比文字色。
- 打錯時 `_key_highlight`：`flash_key` 指定的鍵回傳 `wrong` 色；目標鍵不受影響，繼續亮它自己的手指色。

- [ ] **Step 1: 寫失敗的測試**

```python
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
    assert canvas._key_highlight(_spec(canvas, "t")).name() == THEMES["light"]["finger_index"]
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
```

- [ ] **Step 2: 確認失敗** — Run: `PYTHONPATH=. $PY -m pytest tests/test_keyboard_canvas.py -q`，Expected: 3 failed（AttributeError）
- [ ] **Step 3: 實作**
- [ ] **Step 4: 確認通過且未破壞既有測試** — Run: `PYTHONPATH=. $PY -m pytest tests/test_keyboard_canvas.py tests/test_hand3d.py tests/test_programmer_panel.py -q`，Expected: 全數通過
- [ ] **Step 5: Commit**（需使用者同意）— `feat(gui): canvas guidance toggle, dual labels, wrong-key flash`

---

### Task 5: 回合成績單

**Files:**
- Create: `typefaster/gui/summary_card.py`
- Test: `tests/test_summary_card.py`

**Interfaces:**
- Consumes: `RoundSummary`（核心）；`sid_label`（Task 2）；`get_key_specs`（`core.layout`）
- Produces:
  - `trend(rounds: list[dict], limit: int = 20) -> list[float]`：最後 `limit` 回合的 `speed`
  - `comparison(rounds: list[dict]) -> tuple[float | None, float | None]`：`(最新 − 前一回合, 最新 − 先前最佳)`；回合數少於 2 時 `(None, None)`
  - `heat_color(accuracy: float | None, theme: dict) -> QColor`：`None` → `key`；`>= 0.95` → `correct`；`<= 0.70` → `wrong`；其間在兩色間線性內插
  - `class SummaryCard(QWidget)`：
    - `show_summary(summary: RoundSummary, rounds: list[dict], key_accuracy: dict[str, float], theme: dict, notice: str = "") -> None`（顯示並 `raise_()`）
    - 文字元件屬性：`speed_label`、`accuracy_label`、`compare_label`、`weakest_label`、`unlocked_label`、`notice_label`、`hint_label`

顯示定值（文字照抄）：

- `speed_label`：`"{speed:.0f} WPM"` 或 `"{speed:.0f} 鍵/分"`（`kpm`）
- `accuracy_label`：`"正確率 {accuracy*100:.0f}%"`
- `compare_label`：兩者皆 `None` → `"第一回合，之後會顯示進步幅度"`；否則 `"比上一回合 {±d:.0f}　距個人最佳 {±d:.0f}"`，正數帶 `+`。本回合即最佳（第二項 ≥ 0）時第二段改為 `"個人最佳"`。
- `weakest_label`：`"還弱的鍵：" + "、".join(sid_label(...))`；沒有時 `"沒有特別弱的鍵"`
- `unlocked_label`：`"解鎖新鍵：{sid_label}"`；沒有時隱藏
- `notice_label`：`notice` 非空時顯示，否則隱藏
- `hint_label`：`"按 Enter 開始下一回合"`
- 趨勢線：`trend()` 點數 ≥ 2 時以 `accent` 色折線繪製，最後一點加實心圓；少於 2 點不畫。
- 熱圖：依 `get_key_specs()` 的 `row`／`x`／`width` 畫縮小鍵盤，每鍵填 `heat_color(key_accuracy.get(spec.id))`，鍵上不寫字。
- 卡片為扁平圓角矩形（`board` 底、`key_border` 框），置中於父元件，寬度為父元件的 60%（最小 520、最大 760）；父元件其餘範圍以 `window_bg` 色 70% 不透明蓋住。

- [ ] **Step 1: 寫失敗的測試**

```python
from __future__ import annotations

from PySide6.QtWidgets import QWidget

from typefaster.core.adaptive import RoundSummary
from typefaster.gui.app import THEMES
from typefaster.gui.summary_card import SummaryCard, comparison, heat_color, trend

THEME = THEMES["light"]


def _rounds(*speeds: float) -> list[dict]:
    return [{"speed": s, "accuracy": 0.9, "unit": "wpm", "content": "english"} for s in speeds]


def test_trend_keeps_the_last_twenty() -> None:
    assert trend(_rounds(*range(30))) == [float(n) for n in range(10, 30)]
    assert trend([]) == []


def test_comparison_needs_an_earlier_round() -> None:
    assert comparison([]) == (None, None)
    assert comparison(_rounds(30)) == (None, None)
    assert comparison(_rounds(40, 30, 36)) == (6.0, -4.0)
    assert comparison(_rounds(30, 36)) == (6.0, 6.0)


def test_heat_colour_runs_from_wrong_to_correct() -> None:
    assert heat_color(None, THEME).name() == THEME["key"]
    assert heat_color(1.0, THEME).name() == THEME["correct"]
    assert heat_color(0.5, THEME).name() == THEME["wrong"]
    middle = heat_color(0.825, THEME).name()
    assert middle not in (THEME["correct"], THEME["wrong"])


def _card(qapp) -> SummaryCard:
    host = QWidget()
    host.resize(1280, 800)
    card = SummaryCard(host)
    card._host = host  # keep the parent alive for the test
    return card


def test_first_round_shows_no_comparison(qapp) -> None:
    card = _card(qapp)
    summary = RoundSummary("english", 60.0, 31.4, "wpm", 0.957, 157, 164, (), ())
    card.show_summary(summary, _rounds(31.4), {}, THEME)
    assert card.speed_label.text() == "31 WPM"
    assert card.accuracy_label.text() == "正確率 96%"
    assert card.compare_label.text() == "第一回合，之後會顯示進步幅度"
    assert card.weakest_label.text() == "沒有特別弱的鍵"
    assert card.unlocked_label.isHidden() and card.notice_label.isHidden()
    assert not card.grab().toImage().isNull()


def test_later_round_shows_deltas_weak_keys_and_unlock(qapp) -> None:
    card = _card(qapp)
    summary = RoundSummary("zhuyin", 60.0, 120.0, "kpm", 0.9, 108, 120, ("ㄇ", " ", "UPPER"), ("ㄧ",))
    card.show_summary(summary, _rounds(100, 130, 120), {"a": 0.6}, THEME, notice="進度無法存檔")
    assert card.speed_label.text() == "120 鍵/分"
    assert card.compare_label.text() == "比上一回合 -10　距個人最佳 -10"
    assert card.weakest_label.text() == "還弱的鍵：ㄇ、空白鍵、大寫"
    assert card.unlocked_label.text() == "解鎖新鍵：ㄧ" and not card.unlocked_label.isHidden()
    assert card.notice_label.text() == "進度無法存檔"


def test_new_best_is_called_out(qapp) -> None:
    card = _card(qapp)
    summary = RoundSummary("english", 60.0, 36.0, "wpm", 0.97, 180, 186, (), ())
    card.show_summary(summary, _rounds(30, 36), {}, THEME)
    assert card.compare_label.text() == "比上一回合 +6　個人最佳"
```

- [ ] **Step 2: 確認失敗** — Run: `PYTHONPATH=. $PY -m pytest tests/test_summary_card.py -q`，Expected: FAIL（ImportError）
- [ ] **Step 3: 實作**
- [ ] **Step 4: 確認通過** — Expected: 6 passed
- [ ] **Step 5: Commit**（需使用者同意）— `feat(gui): round summary card`

---

### Task 6: 左上選單與模糊背景

**Files:**
- Create: `typefaster/gui/menu_panel.py`
- Test: `tests/test_menu_panel.py`

**Interfaces:**
- Consumes: `SCREENS`、`LABEL_CHOICES`、`HAND_MODES`（Task 2）
- Produces:
  - `blurred(pixmap: QPixmap, strength: int = 10) -> QPixmap`：同尺寸；以縮小為 1/strength 再平滑放大實作，再疊一層 35% 不透明黑色
  - `class Backdrop(QWidget)`：`capture(source: QWidget) -> None`（擷取 `source` 的畫面、模糊後顯示，並把自己鋪滿 `source`）；訊號 `clicked`
  - `class MenuPanel(QFrame)`：
    - 訊號 `changed = Signal(str, object)`，第一個參數為 `"screen" | "labels" | "hands" | "dark"`
    - `set_values(screen: str, labels: str, hands: str, dark: bool) -> None`（不發訊號）
    - `apply_theme(theme: dict) -> None`
    - `buttons: dict[tuple[str, object], QPushButton]`（鍵為 `(類別, 值)`，供測試與鍵盤操作）

顯示定值（文字照抄）：

| 區塊標題 | 選項（值 → 文字） |
|---|---|
| 練習內容 | english → 英文、zhuyin → 注音、code → 程式符號、shortcuts → 編輯器快捷鍵 |
| 鍵帽標籤 | auto → 自動、english → 英文、zhuyin → 注音、both → 兩者 |
| 手的引導 | on → 開、auto → 自動淡出、off → 關 |
| 深色模式 | True → 開、False → 關 |

- 直向條列：每個區塊一個小標題（`muted`、10px、字距 1.2px），下方選項各一列，左對齊，寬 220。選中的選項為 `accent` 底、`accent_text` 字的扁平圓角列；未選中為透明底、`text` 字。無漸層、無陰影。
- 面板為 `board` 底、`key_border` 框、圓角 14。所有按鈕 `setFocusPolicy(NoFocus)`，避免搶走視窗的鍵盤焦點。
- 點選項：更新選中狀態並發出 `changed`；點已選中的不發訊號。

- [ ] **Step 1: 寫失敗的測試**

```python
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import QWidget

from typefaster.gui.app import THEMES
from typefaster.gui.menu_panel import Backdrop, MenuPanel, blurred


def test_menu_lists_every_choice_in_chinese(qapp) -> None:
    menu = MenuPanel()
    texts = {key: button.text() for key, button in menu.buttons.items()}
    assert texts[("screen", "code")] == "程式符號" and texts[("screen", "shortcuts")] == "編輯器快捷鍵"
    assert texts[("labels", "both")] == "兩者" and texts[("hands", "auto")] == "自動淡出"
    assert texts[("dark", True)] == "開" and len(texts) == 13


def test_set_values_is_silent_and_clicks_report_changes(qapp) -> None:
    menu = MenuPanel()
    seen: list[tuple] = []
    menu.changed.connect(lambda kind, value: seen.append((kind, value)))
    menu.set_values("zhuyin", "both", "auto", True)
    assert seen == [] and menu.buttons[("screen", "zhuyin")].isChecked()
    menu.buttons[("screen", "code")].click()
    menu.buttons[("screen", "code")].click()      # already selected
    menu.buttons[("dark", False)].click()
    assert seen == [("screen", "code"), ("dark", False)]
    assert not menu.buttons[("screen", "zhuyin")].isChecked()


def test_buttons_never_take_keyboard_focus(qapp) -> None:
    menu = MenuPanel()
    assert all(b.focusPolicy() == Qt.FocusPolicy.NoFocus for b in menu.buttons.values())


def test_blur_keeps_the_size_and_darkens(qapp) -> None:
    source = QPixmap(200, 120)
    source.fill(QColor("#ffffff"))
    result = blurred(source)
    assert result.size() == source.size()
    assert result.toImage().pixelColor(100, 60).lightness() < 200


def test_backdrop_covers_its_source_and_reports_clicks(qapp) -> None:
    host = QWidget()
    host.resize(640, 400)
    backdrop = Backdrop(host)
    backdrop.capture(host)
    assert backdrop.geometry() == host.rect() and not backdrop.isHidden()
    menu = MenuPanel(host)
    menu.apply_theme(THEMES["dark"])
    assert not menu.grab().toImage().isNull()
```

- [ ] **Step 2: 確認失敗** — Run: `PYTHONPATH=. $PY -m pytest tests/test_menu_panel.py -q`，Expected: FAIL（ImportError）
- [ ] **Step 3: 實作**
- [ ] **Step 4: 確認通過** — Expected: 5 passed
- [ ] **Step 5: Commit**（需使用者同意）— `feat(gui): corner menu with blurred backdrop`

---

### Task 7: 課程只留快捷鍵

**Files:**
- Modify: `typefaster/core/programmer_training.py`、`typefaster/gui/programmer_panel.py`、`docs/PROGRAMMER_CURRICULUM_DESIGN.md`
- Test: `tests/test_programmer_training.py`、`tests/test_programmer_panel.py`（修改）

**Interfaces:**
- Produces: `load_programmer_curriculum()` 只回傳 id 為 `"shortcuts"` 的一課；`ProgrammerTrainingPanel` 只有一課時隱藏 `lesson_selector` 與其「課程」標題。其餘公開介面不變。

- [ ] **Step 1: 改寫測試。** 在兩個測試檔中：選用已移除課程的測試，若在測通用行為（計分、重來、教練文字）就改用 `"shortcuts"` 課與其題目；若只在測被移除課程的內容就刪除。新增：

```python
# tests/test_programmer_training.py
def test_only_the_shortcut_lesson_remains() -> None:
    curriculum = load_programmer_curriculum()
    assert [lesson.id for lesson in curriculum.lessons] == ["shortcuts"]

# tests/test_programmer_panel.py
def test_single_lesson_hides_the_selector() -> None:
    _app()
    panel = ProgrammerTrainingPanel()
    assert panel.lesson_selector.isHidden()
```

（`test_main_window_exposes_free_practice_and_programmer_course_tabs` 留到 Task 8 一併替換，本 Task 先不動。）

- [ ] **Step 2: 確認失敗** — Run: `PYTHONPATH=. $PY -m pytest tests/test_programmer_training.py tests/test_programmer_panel.py -q`，Expected: 新增的 2 項失敗
- [ ] **Step 3: 實作**；在 `docs/PROGRAMMER_CURRICULUM_DESIGN.md` 開頭加一段，說明其餘三課已由自適應練習取代，並連到本次設計文件。
- [ ] **Step 4: 確認通過** — Expected: 兩檔全數通過
- [ ] **Step 5: Commit**（需使用者同意）— `refactor(curriculum): keep only the shortcut lesson`

---

### Task 8: 視窗重組

**Files:**
- Modify: `typefaster/gui/app.py`（`TypeFasterWindow`、`main`）、`README.md`、`pyproject.toml` 與 `typefaster.pyproject` 的檔案清單（加入四個新 gui 模組）
- Test: `tests/test_practice_window.py`；修改 `tests/test_programmer_panel.py`（刪除 `test_main_window_exposes_free_practice_and_programmer_course_tabs`）

**Interfaces:**
- Consumes: `PracticeController`、`Status`（Task 2）；`TextLine`（Task 3）；`KeyboardCanvas` 新介面（Task 4）；`SummaryCard`（Task 5）；`MenuPanel`、`Backdrop`（Task 6）；`ProgrammerTrainingPanel`（Task 7）
- Produces:
  - `TypeFasterWindow(profile_path: Path | None = None, clock: Callable[[], float] = time.monotonic)`
  - 屬性：`controller`、`text_line`、`hint_label`、`status_label`、`canvas`、`summary_card`、`menu`、`backdrop`、`menu_button`、`stack`（`QStackedWidget`：第 0 頁練習、第 1 頁 `programmer_panel`）、`menu_open: bool`
  - `_tick() -> None`：計時器的槽函式（更新狀態行、呼叫 `controller.tick()`、必要時顯示成績單）；測試直接呼叫它
  - `main()`：`QApplication.setApplicationName("TypeFaster")`，以 `Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)) / "profile.json"` 建立視窗

移除：`QTabWidget`、`PracticeSession` 的使用、`mode_group`、`label_group`、`hands_checkbox`、`dark_checkbox`、置中浮動 HUD 及其動畫與樣式、`target_label`、`_tint_target`。`typefaster/core/session.py` 本身保留不動。

版面（由上而下）：

```
[☰]                                      ← menu_button，左上，32×32，扁平
        the quick brown fox jumps          ← text_line，高 96
   按到 R，應該是 T（左手食指）             ← hint_label，置中，14px；無訊息時留空但保留高度
        00:42   38 WPM   96%               ← status_label，置中，12px，muted
   ┌────────── canvas（鍵盤＋手）──────────┐
   Esc 離開 · F1 手 · F2 標籤 · F3 深色 · F4 選單   ← footer
```

行為定值：

- `status_label` 文字：`"{mm}:{ss}   {speed:.0f} {WPM|鍵/分}   {accuracy*100:.0f}%"`，剩餘時間無條件進位到秒。以 100 毫秒 `QTimer` 更新，同一個計時器呼叫 `controller.tick()`。
- 按鍵：忽略 `event.isAutoRepeat()`；忽略帶 Ctrl／Alt／Meta 的按鍵；Shift 左右手判定沿用現有 `SHIFT_SCAN_CODES` 與 `_held_shifts`。
- 每次 `press` 後：`text_line.set_prompt(session.prompt, session.position)`；`canvas.set_guide(session.current_guide)`；`canvas.set_guidance(controller.guidance_visible())`；`text_line` 的 `accent` 設為當前目標手指的顏色。打錯：`canvas.flash_key(keystroke.typed_key_id, False)`、`text_line.flash_error()`、`hint_label` 顯示 `controller.error_hint(...)`，140 毫秒後 `canvas.clear_flash()`；提示文字保留到下一次打對。打對：清空 `hint_label`，不閃綠色。
- 回合結束（`press` 的 `round_done` 或 `tick()` 有回傳）：`summary_card.show_summary(summary, controller.history(), controller.key_accuracy(), theme, notice)`。`notice`：`controller.save_failed` → `"進度無法存檔，這次的結果只保留到關閉程式為止"`；否則空字串。成績單顯示期間只接受 Enter／Return（`controller.next_round()`、隱藏成績單、刷新畫面）與 Esc、F3、F4。
- `controller.recovered` 為真時，啟動後 `hint_label` 顯示 `"先前的進度檔無法讀取，已另存備份並重新開始"`，第一次按鍵後清除。
- 選單：`menu_button` 或 F4 切換。開啟：`controller.pause()`、`backdrop.capture(self)`、`menu` 顯示於 `(16, 56)` 並 `raise_()`、`menu_open = True`。關閉（F4、Esc、點 backdrop）：隱藏兩者、`controller.resume()`、`setFocus()`。選單開啟時所有打字按鍵都不送進 `controller.press`。
- `menu.changed`：`screen` → `controller.set_screen`，`stack` 切到對應頁，`canvas.set_practice_mode(controller.content_id)`，刷新；`labels` → `controller.set_labels` + `canvas.set_label_mode`；`hands` → `controller.set_hands` + `canvas.set_guidance(...)`；`dark` → `controller.set_dark` + 套用主題到全部元件。主題改變時選單維持開啟，並重新 `backdrop.capture(self)`（先暫時隱藏選單與 backdrop 再擷取）。
- 畫面為 `shortcuts` 時按鍵轉給 `programmer_panel.keyPressEvent`（F3、F4、Esc 除外）。
- F1 依序切換 `HAND_MODES`，F2 依序切換 `LABEL_CHOICES`，F3 切換深色；三者都同步更新 `menu.set_values(...)`。
- Esc：選單開著就關選單，否則關閉視窗。`closeEvent` 呼叫 `controller.save()`。
- 視窗啟動時依 `controller` 的四個設定還原畫面。

- [ ] **Step 1: 寫失敗的測試**

```python
from __future__ import annotations

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

from typefaster.core.adaptive.session import HARD_STOP_SECONDS
from typefaster.gui.app import TypeFasterWindow


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def _window(qapp, tmp_path=None):
    clock = Clock()
    path = tmp_path / "profile.json" if tmp_path else None
    window = TypeFasterWindow(path, clock=clock)
    window.resize(1280, 800)
    window.show()
    qapp.processEvents()
    return window, clock


def _key(window, key, text="", repeat=False, modifiers=Qt.KeyboardModifier.NoModifier) -> None:
    event = QKeyEvent(QEvent.Type.KeyPress, key, modifiers, text, repeat)
    QApplication.sendEvent(window, event)


def _char(window, text: str, **kwargs) -> None:
    _key(window, Qt.Key.Key_unknown, text, **kwargs)


def test_no_tabs_and_no_old_controls(qapp) -> None:
    window, _ = _window(qapp)
    for name in ("tabs", "mode_group", "label_group", "hud", "target_label"):
        assert not hasattr(window, name)
    assert window.stack.currentIndex() == 0 and window.menu.isHidden()


def test_correct_key_advances_and_wrong_key_explains(qapp) -> None:
    window, _ = _window(qapp)
    target = window.controller.session.current_target
    wrong = "j" if target != "j" else "f"
    _char(window, wrong)
    assert "應該是" in window.hint_label.text() and window.text_line.error_active
    assert window.canvas.flash_key_id == wrong and window.controller.session.position == 0
    _char(window, target)
    assert window.controller.session.position == 1 and window.hint_label.text() == ""


def test_held_key_repeats_and_ctrl_combos_are_ignored(qapp) -> None:
    window, _ = _window(qapp)
    target = window.controller.session.current_target
    _char(window, target, repeat=True)
    _char(window, target, modifiers=Qt.KeyboardModifier.ControlModifier)
    assert window.controller.session.position == 0


def test_menu_pauses_blurs_and_blocks_typing(qapp) -> None:
    window, clock = _window(qapp)
    _char(window, window.controller.session.current_target)
    clock.now = 10.0
    _key(window, Qt.Key.Key_F4)
    assert window.menu_open and not window.menu.isHidden() and not window.backdrop.isHidden()
    assert window.menu.x() < 40 and window.menu.y() < 80
    clock.now = 200.0
    position = window.controller.session.position
    _char(window, window.controller.session.current_target)
    assert window.controller.session.position == position
    assert window.controller.status().remaining == 50.0
    _key(window, Qt.Key.Key_Escape)
    assert not window.menu_open and window.menu.isHidden() and window.isVisible()


def test_menu_choices_drive_the_screen(qapp) -> None:
    window, _ = _window(qapp)
    _key(window, Qt.Key.Key_F4)
    window.menu.buttons[("screen", "zhuyin")].click()
    assert window.controller.content_id == "zhuyin"
    assert window.canvas._effective_label_mode() == "zhuyin"
    window.menu.buttons[("labels", "both")].click()
    assert window.canvas.label_mode == "both"
    window.menu.buttons[("dark", True)].click()
    assert window.canvas.theme == "dark" and window.menu_open
    window.menu.buttons[("screen", "shortcuts")].click()
    assert window.stack.currentIndex() == 1
    window.menu.buttons[("screen", "english")].click()
    assert window.stack.currentIndex() == 0


def test_function_keys_cycle_settings_and_update_the_menu(qapp) -> None:
    window, _ = _window(qapp)
    _key(window, Qt.Key.Key_F1)
    assert window.controller.hands == "auto" and window.menu.buttons[("hands", "auto")].isChecked()
    _key(window, Qt.Key.Key_F2)
    assert window.controller.labels == "english"
    _key(window, Qt.Key.Key_F3)
    assert window.controller.dark is True and window.canvas.theme == "dark"


def test_round_end_shows_the_card_and_enter_starts_again(qapp) -> None:
    window, clock = _window(qapp)
    _char(window, window.controller.session.current_target)
    clock.now = HARD_STOP_SECONDS + 1
    window._tick()
    assert not window.summary_card.isHidden()
    assert window.summary_card.compare_label.text() == "第一回合，之後會顯示進步幅度"
    position = window.controller.session.position
    _char(window, window.controller.session.current_target)
    assert window.controller.session.position == position      # typing is blocked
    _key(window, Qt.Key.Key_Return)
    assert window.summary_card.isHidden() and window.controller.status().remaining == 60.0
    assert window.status_label.text().startswith("01:00")


def test_progress_and_settings_come_back_after_restart(qapp, tmp_path) -> None:
    window, clock = _window(qapp, tmp_path)
    _key(window, Qt.Key.Key_F3)
    _char(window, window.controller.session.current_target)
    clock.now = HARD_STOP_SECONDS + 1
    window._tick()
    window.close()
    again, _ = _window(qapp, tmp_path)
    assert again.controller.dark is True and again.canvas.theme == "dark"
    assert len(again.controller.history()) == 1


def test_recovered_profile_is_announced_once(qapp, tmp_path) -> None:
    (tmp_path / "profile.json").write_text("{broken", encoding="utf-8")
    window, _ = _window(qapp, tmp_path)
    assert "無法讀取" in window.hint_label.text()
    _char(window, window.controller.session.current_target)
    assert window.hint_label.text() == ""


def test_unsavable_profile_is_mentioned_on_the_card(qapp, tmp_path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    clock = Clock()
    window = TypeFasterWindow(blocker / "profile.json", clock=clock)
    window.show()
    _char(window, window.controller.session.current_target)
    clock.now = HARD_STOP_SECONDS + 1
    window._tick()
    assert "無法存檔" in window.summary_card.notice_label.text()
```

- [ ] **Step 2: 確認失敗** — Run: `PYTHONPATH=. $PY -m pytest tests/test_practice_window.py -q`，Expected: 10 failed（TypeError：`TypeFasterWindow` 不接受參數）
- [ ] **Step 3: 實作視窗**，並刪除 `tests/test_programmer_panel.py` 中的分頁測試。
- [ ] **Step 4: 更新 README**：練習方式改為回合制與自適應解鎖、四種練習內容、左上選單與 F1–F4、進度檔位置；移除「按下的手指會上色」等已不成立的敘述。
- [ ] **Step 5: 整包驗證**

Run: `PYTHONPATH=. $PY -m pytest -q`
Expected: 全數通過，0 failed

Run: `$PY -m ruff check typefaster tests`
Expected: `All checks passed!`

- [ ] **Step 6: 截圖檢查**

以 offscreen 產生四張圖：英文回合中（深色）、打錯當下（淺色）、選單開啟（深色）、成績單（淺色）。逐張確認：文字行與鍵盤沒有被任何元件擋住（選單開啟那張除外）、提示行文字完整、選單在左上且後方模糊、成績單的趨勢線與熱圖有畫出來。

- [ ] **Step 7: Commit**（需使用者同意）— `feat(gui): adaptive practice screen`

---

### Task 9: 手的連續動畫（使用者 2026-12-19 要求併入本計畫；實作設計文件 5.3）

**Files:**
- Create: `typefaster/gui/hand_motion.py`
- Modify: `typefaster/gui/hand3d.py`（公開 `within_reach`）、`typefaster/gui/app.py`（`KeyboardCanvas` 的手部更新、視窗傳入接下來的鍵、選單開啟的滑入）
- Test: `tests/test_hand_motion.py`、`tests/test_keyboard_canvas.py`（加測試）

**Interfaces:**
- Consumes: `AdaptiveSession.upcoming(count)`、`build_key_guide`、`HandRig`、`HandPose`、`pose_for_keys`
- Produces:
  - `hand3d.within_reach(rig, finger, target_xy, palm_shift) -> bool`
  - `hand_motion.AHEAD_WEIGHTS = (1.0, 0.55, 0.3, 0.15)`（當前鍵與其後三鍵）、`OMEGA = 24.0`（彈簧自然頻率，rad/s）
  - `hand_motion.steps_for(guides: Sequence[KeyGuide]) -> dict[str, list[dict[str, str]]]`：每隻手一串 `{finger: key_id}`，與 `guides` 等長（該步不用這隻手時為空字典）
  - `hand_motion.target_pose(rig, key_rects, steps: Sequence[Mapping[str, str]]) -> HandPose`
  - `hand_motion.spring_step(pos, vel, target, dt, omega=OMEGA) -> tuple[np.ndarray, np.ndarray]`（臨界阻尼，解析解，任何 `dt` 都穩定）
  - `class hand_motion.HandMotion`：`snap(pose)`、`retarget(pose)`、`step(dt) -> bool`（仍在動則 `True`）、`pose(lift) -> HandPose`（依指尖水平速度抬高）、`settled`
  - `KeyboardCanvas.set_upcoming(guides: Sequence[KeyGuide]) -> None`（`set_guide(g)` 等同 `set_upcoming([g])`）；`KeyboardCanvas._advance_hands(dt: float | None = None)`（測試可直接給 `dt`）

行為定值：

- `target_pose`：`steps[0]` 的手指照 `pose_for_keys` 壓在鍵上。之後第 i 步（權重 `AHEAD_WEIGHTS[i]`）用到、且尚未被較早步驟佔用的手指，指尖水平位置從目前位置往該鍵移動「權重」比例並保持懸空；拇指不預移。手掌位移為各步 `pose_for_keys(...).palm_shift` 依權重的加權平均（沒用到這隻手的步驟以零位移計、權重減半），但若使當前按鍵手指搆不到（`within_reach` 為假）就逐步退回只看當前步的位移。未被指定的手指隨手掌位移差移動 55%（拇指 100%）。
- 彈簧狀態為手掌 2 維加指尖 15 維；`retarget` 只換目標，位置與速度不變（不瞬移、不排隊）。位置誤差 < 0.3 像素且速度 < 3 像素／秒視為靜止，停止計時器並以全品質重畫。
- 抬指：繪製用的指尖高度加上 `7mm × min(1, 水平速率 / 150mm/s)`；不改彈簧狀態。
- 每隻手各自快取影像，只重畫有在動的那隻手。
- 視窗每次按鍵後呼叫 `canvas.set_upcoming([build_key_guide(t) for t in session.upcoming(4)])`。亮鍵只看第一個。
- 選單開啟時由左側滑入並淡入（160 毫秒）；關閉為立即。

- [ ] **Step 1: 寫失敗的測試**（彈簧不過衝且收斂；`retarget` 當下位置不變；閒置的手的手指朝它的下一鍵靠近但未到；較遠的步影響較小；當前按鍵手指仍在鍵上；畫布換目標後第一幀不跳、推進 1 秒後到位）
- [ ] **Step 2: 確認失敗** — Run: `PYTHONPATH=. $PY -m pytest tests/test_hand_motion.py tests/test_keyboard_canvas.py -q`
- [ ] **Step 3: 實作**
- [ ] **Step 4: 確認通過**，並量測動畫中單幀繪製時間
- [ ] **Step 5: Commit**（需使用者同意）— `feat(gui): continuous look-ahead hand motion`
