# Adaptive Training Core Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 建立不依賴 Qt 的自適應訓練核心：回合、計時、每鍵統計、解鎖、出題、存檔。

**Architecture:** 新子套件 `typefaster/core/adaptive/`，六個小模組各管一件事。時間一律由呼叫端以秒數傳入，核心不讀時鐘、不碰 Qt、不決定存檔位置。現有 `session.py`、`programmer_training.py` 與 GUI 在本計畫中都不動。

**Tech Stack:** Python 3.12 標準函式庫、pytest、ruff。

**Spec:** `docs/superpowers/specs/2026-12-19-adaptive-practice-ux-design.md`（本計畫實作其第 5.1 節；5.2–5.4 各有後續計畫）

## Global Constraints

- 不新增任何第三方相依，不從網路下載任何檔案；題庫由施工者自行編寫。
- 所有檔案使用 LF 換行。用 Python 改既有檔案時以 `newline=''` 讀寫。
- 不修改 `typefaster/gui/` 與現有 `typefaster/core/*.py`（Task 6 的 `__init__.py` 匯出除外）。
- 未經使用者明確同意不得 `git commit`；各 Task 的 Commit 步驟在取得同意前跳過。
- 執行環境：`C:/Users/user/miniforge3/envs/typefaster/python.exe`，於 `D:/Code/TypeFaster` 以 `PYTHONPATH=.` 執行。以下指令中的 `$PY` 即此直譯器。
- 規格定值：回合 60 秒、強制結束 75 秒、統計視窗 30 次、最少樣本 20 次、達標正確率 0.95、每回合最多解鎖 1 個、WPM 以 5 個字元為一字、注音以每分鐘按鍵數計。

## Review Focus

1. 存檔損毀、被截斷或版本不符 → 應以全新進度啟動、把壞檔改名保留、並回報 `recovered=True`，不得拋例外。（Task 6）
2. 已解鎖的鍵太少，題庫裡沒有任何可打的詞 → 出題器仍必須回傳一題。（Task 4）
3. 使用者中途離開很久才按下一鍵 → 該次間隔不得計入反應時間。（Task 1、5）
4. 60 秒到了但使用者停在詞的中間不再打 → 75 秒必須能強制結束並產生成績單。（Task 5）
5. 非單一字元的輸入（空字串、輸入法組字串、功能鍵）→ `submit` 回傳 `None`，不改變任何狀態。（Task 5）

---

## 檔案結構

| 檔案 | 責任 |
|---|---|
| `typefaster/core/adaptive/__init__.py` | 對外匯出 |
| `typefaster/core/adaptive/stats.py` | 每鍵滾動統計 |
| `typefaster/core/adaptive/content.py` | 三種內容的起始鍵、解鎖順序、解鎖判定 |
| `typefaster/core/adaptive/corpus.py` | 讀題庫檔，轉成按鍵序列 |
| `typefaster/core/adaptive/generator.py` | 依已解鎖鍵與弱點出題 |
| `typefaster/core/adaptive/session.py` | 一回合的進行、計分、成績單 |
| `typefaster/core/adaptive/store.py` | 進度的 JSON 讀寫 |
| `typefaster/core/adaptive/data/*.txt` | 題庫 |
| `tests/test_adaptive_*.py` | 每個模組一個測試檔 |

---

### Task 1: 每鍵統計

**Files:**
- Create: `typefaster/core/adaptive/__init__.py`（空檔）、`typefaster/core/adaptive/stats.py`
- Test: `tests/test_adaptive_stats.py`

**Interfaces:**
- Produces:
  - `WINDOW = 30`、`MIN_SAMPLES = 20`、`MAX_INTERVAL_MS = 2000.0`
  - `stat_id(target: str) -> str`：ASCII 大寫字母回傳 `"UPPER"`，其餘回傳 `target` 本身。
  - `class KeyStats`：
    - `record(target: str, correct: bool, interval_ms: float | None) -> None`
    - `samples(sid: str) -> int`
    - `accuracy(sid: str) -> float`（無樣本為 `0.0`）
    - `interval_ms(sid: str) -> float | None`（視窗內「正確且有間隔」樣本的平均；沒有則 `None`）
    - `median_interval_ms() -> float | None`（所有有值的鍵的 `interval_ms` 的中位數）
    - `to_dict() -> dict`、`KeyStats.from_dict(data: dict) -> KeyStats`

- [ ] **Step 1: 寫失敗的測試**

```python
from typefaster.core.adaptive.stats import KeyStats, stat_id, WINDOW


def test_uppercase_letters_share_one_bucket() -> None:
    assert stat_id("A") == stat_id("Z") == "UPPER"
    assert stat_id("a") == "a" and stat_id("?") == "?" and stat_id("ㄇ") == "ㄇ"


def test_accuracy_uses_only_the_last_window() -> None:
    stats = KeyStats()
    for _ in range(WINDOW):
        stats.record("a", False, None)
    for _ in range(WINDOW):
        stats.record("a", True, 200.0)
    assert stats.samples("a") == WINDOW
    assert stats.accuracy("a") == 1.0


def test_unknown_key_has_no_data() -> None:
    stats = KeyStats()
    assert stats.samples("q") == 0
    assert stats.accuracy("q") == 0.0
    assert stats.interval_ms("q") is None
    assert stats.median_interval_ms() is None


def test_long_pauses_and_wrong_keys_do_not_count_as_reaction_time() -> None:
    stats = KeyStats()
    stats.record("a", True, 300.0)
    stats.record("a", True, 9000.0)   # walked away
    stats.record("a", False, 100.0)   # wrong key
    stats.record("a", True, None)     # first key of a round
    assert stats.interval_ms("a") == 300.0
    assert stats.samples("a") == 4


def test_round_trips_through_a_dict() -> None:
    stats = KeyStats()
    stats.record("A", True, 250.0)
    stats.record("ㄇ", False, None)
    again = KeyStats.from_dict(stats.to_dict())
    assert again.accuracy("UPPER") == 1.0
    assert again.interval_ms("UPPER") == 250.0
    assert again.samples("ㄇ") == 1
```

- [ ] **Step 2: 確認測試失敗**

Run: `PYTHONPATH=. $PY -m pytest tests/test_adaptive_stats.py -q`
Expected: FAIL，`ModuleNotFoundError: typefaster.core.adaptive`

- [ ] **Step 3: 實作 `stats.py`**

每個 `sid` 存一個 `collections.deque(maxlen=WINDOW)`，元素為 `(correct, interval_ms | None)`。`record` 內：`interval_ms` 大於 `MAX_INTERVAL_MS` 或該次不正確時，存成 `None`。`to_dict` 輸出 `{sid: [[correct, interval], ...]}`；`from_dict` 忽略格式不對的項目而不拋例外。

- [ ] **Step 4: 確認測試通過**

Run: `PYTHONPATH=. $PY -m pytest tests/test_adaptive_stats.py -q`
Expected: 5 passed

- [ ] **Step 5: Commit**（需使用者同意）

```bash
git add typefaster/core/adaptive/__init__.py typefaster/core/adaptive/stats.py tests/test_adaptive_stats.py
git commit -m "feat(adaptive): rolling per-key statistics"
```

---

### Task 2: 內容與解鎖

**Files:**
- Create: `typefaster/core/adaptive/content.py`
- Test: `tests/test_adaptive_content.py`

**Interfaces:**
- Consumes: `KeyStats`、`MIN_SAMPLES`（Task 1）
- Produces:
  - `CONTENTS = ("english", "zhuyin", "code")`、`MASTERY = 0.95`
  - `@dataclass(frozen=True) class Content: id: str; start: tuple[str, ...]; order: tuple[str, ...]`（元素皆為 stat id）
  - `get_content(content_id: str) -> Content`（未知 id 拋 `ValueError`）
  - `is_mastered(sid: str, stats: KeyStats) -> bool`：`samples >= MIN_SAMPLES and accuracy >= MASTERY`
  - `class Progress`：
    - `Progress(content_id: str, unlocked_count: int = 0)`
    - `unlocked() -> tuple[str, ...]`：`start + order[:unlocked_count]`，不含空白鍵
    - `newest() -> str | None`：最近解鎖的那一個，尚未解鎖任何鍵時為 `None`
    - `try_unlock(stats: KeyStats) -> str | None`：`unlocked()` 全部達標且還有下一個時，`unlocked_count += 1` 並回傳新解鎖的 sid；否則回傳 `None`

定值（照抄）：

```python
_ENGLISH_START = tuple("asdfjkl;")
_ENGLISH_ORDER = (*"etoinrhucmpgywbvxqz", *",.'?", "UPPER", *"1234567890", *'!:"()-')

_ZHUYIN_START = tuple("ㄇㄋㄎㄑㄨㄜㄠㄤ")
_ZHUYIN_ORDER = tuple("ㄧˋˊㄉˇㄕㄢㄅㄓㄐㄥㄌㄒㄏㄛㄣㄍㄩㄟㄚㄗㄡ˙ㄞㄖㄊㄔㄈㄘㄙㄆㄝㄦ")

_CODE_START = (*"abcdefghijklmnopqrstuvwxyz", *"0123456789", ";")
_CODE_ORDER = (*"().,=_\"':{}[]/-+*<>!#&|\\%@$^~`?", "UPPER")
```

- [ ] **Step 1: 寫失敗的測試**

```python
import pytest

from typefaster.core.adaptive.content import CONTENTS, Progress, get_content, is_mastered
from typefaster.core.adaptive.stats import MIN_SAMPLES, KeyStats
from typefaster.core.layout import ZHUYIN_MAPPING, build_key_guide


def _master(stats: KeyStats, sids) -> None:
    for sid in sids:
        for _ in range(MIN_SAMPLES):
            stats.record("A" if sid == "UPPER" else sid, True, 200.0)


@pytest.mark.parametrize("content_id", CONTENTS)
def test_every_key_is_listed_once_and_has_a_finger(content_id: str) -> None:
    content = get_content(content_id)
    keys = content.start + content.order
    assert len(keys) == len(set(keys))
    for sid in keys:
        if sid != "UPPER":
            build_key_guide(sid)  # raises if the key is not on the keyboard


def test_english_and_zhuyin_start_on_the_home_row() -> None:
    assert get_content("english").start == tuple("asdfjkl;")
    assert get_content("zhuyin").start == tuple("ㄇㄋㄎㄑㄨㄜㄠㄤ")


def test_zhuyin_covers_every_symbol_on_the_layout() -> None:
    content = get_content("zhuyin")
    assert set(content.start + content.order) == set(ZHUYIN_MAPPING.values())


def test_code_starts_with_letters_and_digits_unlocked() -> None:
    start = set(get_content("code").start)
    assert set("abcdefghijklmnopqrstuvwxyz0123456789") <= start


def test_nothing_unlocks_until_every_key_is_mastered() -> None:
    stats, progress = KeyStats(), Progress("english")
    _master(stats, "asdfjkl")           # ';' still unpractised
    assert progress.try_unlock(stats) is None
    _master(stats, ";")
    assert progress.try_unlock(stats) == "e"
    assert progress.newest() == "e"
    assert progress.try_unlock(stats) is None   # 'e' itself is new


def test_nineteen_good_samples_are_not_enough() -> None:
    stats = KeyStats()
    for _ in range(MIN_SAMPLES - 1):
        stats.record("a", True, 200.0)
    assert not is_mastered("a", stats)


def test_fully_unlocked_content_stops_unlocking() -> None:
    content = get_content("english")
    stats = KeyStats()
    progress = Progress("english", unlocked_count=len(content.order))
    _master(stats, content.start + content.order)
    assert progress.try_unlock(stats) is None


def test_unknown_content_is_rejected() -> None:
    with pytest.raises(ValueError):
        get_content("klingon")
```

- [ ] **Step 2: 確認測試失敗** — Run: `PYTHONPATH=. $PY -m pytest tests/test_adaptive_content.py -q`，Expected: FAIL（ImportError）
- [ ] **Step 3: 實作 `content.py`**，使用上方定值。
- [ ] **Step 4: 確認測試通過** — Expected: 10 passed
- [ ] **Step 5: Commit**（需使用者同意）— `feat(adaptive): content definitions and unlock rule`

---

### Task 3: 題庫

**Files:**
- Create: `typefaster/core/adaptive/corpus.py`
- Create: `typefaster/core/adaptive/data/english_words.txt`、`english_sentences.txt`、`english_passages.txt`、`zhuyin_words.txt`、`zhuyin_sentences.txt`、`code_tokens.txt`、`code_snippets.txt`
- Test: `tests/test_adaptive_corpus.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class Group: label: str; start: int; length: int`（`label` 是畫面上顯示的文字；`start`/`length` 指向 `targets` 的區段）
  - `@dataclass(frozen=True) class Entry: kind: str; targets: tuple[str, ...]; groups: tuple[Group, ...]`，`kind` 為 `"word" | "sentence" | "passage"`
  - `load_corpus(content_id: str) -> tuple[Entry, ...]`（`lru_cache`；以 `Path(__file__).parent / "data"` 讀檔，UTF-8）
  - `parse_english(line: str, kind: str) -> Entry`、`parse_zhuyin(line: str, kind: str) -> Entry`

題庫格式與數量：

- 一行一題，空行與 `#` 開頭的行略過。
- 英文、程式：整行即要打的文字。每個以空白分隔的詞是一個 `Group`，`label` 為該詞；詞與詞之間的空白鍵算在前一個 Group 的結尾。行尾不補空白。
- 注音：`漢字<TAB>注音`，注音以半形空白分隔音節，音節數必須等於漢字數。每個漢字是一個 `Group`，`label` 為該漢字。音節結尾沒有聲調符號（`ˊˇˋ˙`）者為一聲，在其 targets 末端補一個 `" "`。題庫不含標點。
- 英文句子題庫須包含原課程「清楚地請 AI 協助」的例句（取自 `typefaster/core/programmer_training.py` 該課的 `_text(...)` 目標文字）。
- 程式片段每題單行，不含 Tab 與換行。
- 最低數量：英文單字 300、句子 60、短文 10（每篇 2–3 句）；注音詞 200、句子 60；程式 token 100、片段 60。

- [ ] **Step 1: 寫失敗的測試**

```python
import pytest

from typefaster.core.adaptive.corpus import load_corpus, parse_english, parse_zhuyin
from typefaster.core.layout import ZHUYIN_MAPPING, build_key_guide

MINIMUMS = {
    "english": {"word": 300, "sentence": 60, "passage": 10},
    "zhuyin": {"word": 200, "sentence": 60},
    "code": {"word": 100, "sentence": 60},
}


def test_english_words_become_groups_with_their_trailing_space() -> None:
    entry = parse_english("go far", "sentence")
    assert entry.targets == ("g", "o", " ", "f", "a", "r")
    assert [(g.label, g.start, g.length) for g in entry.groups] == [("go", 0, 3), ("far", 3, 3)]


def test_zhuyin_first_tone_is_typed_with_space() -> None:
    entry = parse_zhuyin("媽媽\tㄇㄚ ㄇㄚ˙", "word")
    assert entry.targets == ("ㄇ", "ㄚ", " ", "ㄇ", "ㄚ", "˙")
    assert [(g.label, g.start, g.length) for g in entry.groups] == [("媽", 0, 3), ("媽", 3, 3)]


def test_zhuyin_syllable_count_must_match_the_characters() -> None:
    with pytest.raises(ValueError):
        parse_zhuyin("你好\tㄋㄧˇ", "word")


@pytest.mark.parametrize("content_id", MINIMUMS)
def test_corpus_is_large_enough_and_fully_typeable(content_id: str) -> None:
    entries = load_corpus(content_id)
    for kind, minimum in MINIMUMS[content_id].items():
        assert sum(e.kind == kind for e in entries) >= minimum
    for entry in entries:
        assert entry.targets and entry.groups
        assert sum(g.length for g in entry.groups) == len(entry.targets)
        for target in entry.targets:
            build_key_guide(target)


def test_zhuyin_corpus_only_uses_layout_symbols() -> None:
    allowed = set(ZHUYIN_MAPPING.values()) | {" "}
    for entry in load_corpus("zhuyin"):
        assert set(entry.targets) <= allowed
```

- [ ] **Step 2: 確認測試失敗** — Run: `PYTHONPATH=. $PY -m pytest tests/test_adaptive_corpus.py -q`，Expected: FAIL（ImportError）
- [ ] **Step 3: 實作 `corpus.py` 並編寫七個題庫檔。** 英文單字須涵蓋只用基準列就能拼的詞（如 `as`、`sad`、`fall`、`flask`、`salad`）至少 30 個，以及每多解鎖一個字母就新增可拼的詞，否則 Task 4 的階梯會卡在字母組合。注音詞同理，須包含只用 `ㄇㄋㄎㄑㄨㄜㄠㄤ` 加聲調即可拼的詞。
- [ ] **Step 4: 確認測試通過** — Expected: 7 passed
- [ ] **Step 5: Commit**（需使用者同意）— `feat(adaptive): practice corpus and parsers`

---

### Task 4: 出題器

**Files:**
- Create: `typefaster/core/adaptive/generator.py`
- Test: `tests/test_adaptive_generator.py`

**Interfaces:**
- Consumes: `KeyStats`、`stat_id`、`MIN_SAMPLES`（Task 1）；`get_content`（Task 2）；`Entry`、`Group`、`load_corpus`（Task 3）
- Produces:
  - `@dataclass(frozen=True) class Prompt: kind: str; targets: tuple[str, ...]; groups: tuple[Group, ...]`，`kind` 為 `"drill" | "word" | "sentence" | "passage"`
  - `key_weight(sid: str, stats: KeyStats) -> float`
  - `next_prompt(content_id: str, unlocked: Collection[str], stats: KeyStats, rng: random.Random) -> Prompt`

演算法（簽名與測試無法決定的部分）：

```text
key_weight(sid) = 1
                + 4 * (1 - accuracy(sid))
                + 2 * slow            # slow = clamp(interval/median - 1, 0, 1)，任一為 None 時為 0
                + 2 if samples(sid) < MIN_SAMPLES else 0

可打的題 = 題中每個 target 的 stat_id 都在 unlocked ∪ {" "} 內。
  英文若 "UPPER" 尚未解鎖，先把整題轉小寫再判斷與出題。

階梯：
  可打的 sentence >= 10 → 70% 出一句 sentence；20% 出「5 個 word 以空白相連」；
                          10% 出 passage（僅當該內容的 order 已全部解鎖，否則改出 sentence）
  否則 可打的 word >= 30 → 80% 出「5 個 word 以空白相連」；20% 出 drill
  否則 → drill

  drill = 4 組，每組 2–5 個字元，字元由 unlocked 依 key_weight 加權抽出，組間以空白分隔，
          kind="drill"，每組一個 Group（label 為該組字元相連）。
          注音內容的 drill 不加空白分隔，每組一個 Group。

  從候選題中抽題時，機率正比於該題各 target 的 key_weight 平均值。
```

- [ ] **Step 1: 寫失敗的測試**

```python
import random

from typefaster.core.adaptive.content import get_content
from typefaster.core.adaptive.generator import key_weight, next_prompt
from typefaster.core.adaptive.stats import MIN_SAMPLES, KeyStats, stat_id


def _typeable(prompt, unlocked) -> bool:
    return all(stat_id(t) in set(unlocked) | {" "} for t in prompt.targets)


def test_a_new_player_gets_something_typeable_on_the_home_row() -> None:
    unlocked = get_content("english").start
    rng = random.Random(1)
    for _ in range(200):
        prompt = next_prompt("english", unlocked, KeyStats(), rng)
        assert prompt.targets and _typeable(prompt, unlocked)
        assert sum(g.length for g in prompt.groups) == len(prompt.targets)


def test_two_keys_still_produce_a_prompt() -> None:
    prompt = next_prompt("zhuyin", ("ㄇ", "ㄠ"), KeyStats(), random.Random(2))
    assert prompt.kind == "drill" and set(prompt.targets) <= {"ㄇ", "ㄠ"}


def test_weak_and_new_keys_weigh_more() -> None:
    stats = KeyStats()
    for _ in range(MIN_SAMPLES):
        stats.record("a", True, 200.0)
        stats.record("s", False, None)
    assert key_weight("s", stats) > key_weight("a", stats)
    assert key_weight("d", stats) > key_weight("a", stats)   # never practised


def test_weak_key_shows_up_more_often() -> None:
    unlocked = get_content("english").start
    stats = KeyStats()
    for sid in unlocked:
        for _ in range(MIN_SAMPLES):
            stats.record(sid, sid != "f", 200.0)
    rng = random.Random(3)
    text = "".join("".join(next_prompt("english", unlocked, stats, rng).targets) for _ in range(300))
    assert text.count("f") > text.count("d")


def test_sentences_appear_once_letters_and_punctuation_are_unlocked() -> None:
    content = get_content("english")
    unlocked = content.start + content.order[: content.order.index("?") + 1]
    rng = random.Random(4)
    kinds = {next_prompt("english", unlocked, KeyStats(), rng).kind for _ in range(200)}
    assert "sentence" in kinds and "passage" not in kinds


def test_capitals_are_lowered_until_unlocked() -> None:
    content = get_content("english")
    unlocked = content.start + content.order[: content.order.index("?") + 1]
    rng = random.Random(5)
    for _ in range(200):
        assert not any(t.isupper() for t in next_prompt("english", unlocked, KeyStats(), rng).targets)


def test_passages_appear_when_everything_is_unlocked() -> None:
    content = get_content("english")
    rng = random.Random(6)
    kinds = {next_prompt("english", content.start + content.order, KeyStats(), rng).kind for _ in range(400)}
    assert "passage" in kinds
```

- [ ] **Step 2: 確認測試失敗** — Run: `PYTHONPATH=. $PY -m pytest tests/test_adaptive_generator.py -q`，Expected: FAIL（ImportError）
- [ ] **Step 3: 實作 `generator.py`**，依上方演算法。
- [ ] **Step 4: 確認測試通過** — Expected: 7 passed。若 `test_sentences_appear_...` 失敗於候選句不足 10 句，回 Task 3 補題庫，不要降低門檻。
- [ ] **Step 5: Commit**（需使用者同意）— `feat(adaptive): weakness-weighted prompt generator`

---

### Task 5: 回合

**Files:**
- Create: `typefaster/core/adaptive/session.py`
- Test: `tests/test_adaptive_session.py`

**Interfaces:**
- Consumes: `KeyStats`、`stat_id`（Task 1）；`Progress`（Task 2）；`Prompt`、`next_prompt`（Task 4）；`typefaster.core.layout` 的 `build_key_guide`、`key_id_for_text`、`ZHUYIN_MAPPING`、`KeyGuide`
- Produces:
  - `ROUND_SECONDS = 60.0`、`HARD_STOP_SECONDS = 75.0`
  - `@dataclass(frozen=True) class Keystroke: target: str; typed: str; correct: bool; wrong_shift: bool; typed_key_id: str | None; round_done: bool`
  - `@dataclass(frozen=True) class RoundSummary: content_id: str; seconds: float; speed: float; speed_unit: str; accuracy: float; correct: int; total: int; weakest: tuple[str, ...]; unlocked: tuple[str, ...]`
    - `speed_unit` 為 `"wpm"`（english、code）或 `"kpm"`（zhuyin）
    - `accuracy` 為 0–1；`weakest` 最多 3 個 stat id；`unlocked` 為本回合新解鎖的 stat id（0 或 1 個）
  - `class AdaptiveSession`：
    - `AdaptiveSession(content_id: str, stats: KeyStats, progress: Progress, rng: random.Random | None = None)`
    - 屬性 `stats: KeyStats`、`progress: Progress`、`prompt: Prompt`、`position: int`、`summary: RoundSummary | None`
    - `current_target -> str`、`current_guide -> KeyGuide`
    - `upcoming(count: int) -> tuple[str, ...]`：從目前位置起最多 `count` 個 target（含目前這個），可跨到下一題
    - `submit(typed: str, held_shift: str | None, now: float) -> Keystroke | None`
    - `remaining(now: float) -> float`：未開始為 `ROUND_SECONDS`，不小於 0
    - `pause(now: float) -> None`、`resume(now: float) -> None`
    - `expire(now: float) -> RoundSummary | None`：已過 `HARD_STOP_SECONDS` 且回合進行中時結束回合並回傳成績單，否則 `None`
    - `next_round() -> None`：清掉 `summary`，換新題，回到未開始狀態

行為定值：

- 回合從第一次有效按鍵起算；暫停期間不計時。
- 對錯判定沿用現有規則：注音 target 以 `ZHUYIN_MAPPING.get(typed.lower()) == target` 判定，其餘以 `typed == target`；需要 Shift 的 target 若 `held_shift` 有值且不等於 `current_guide.shift_key_id`，判為錯誤且 `wrong_shift=True`。
- 打對才前進；打錯留在原位。
- 計分只看每個位置的「第一次」按鍵：第一次就對 → `stats.record(target, True, interval)`；第一次錯 → `stats.record(target, False, None)`，之後在同一位置再按不重複記錄。`total` 為已嘗試的位置數，`correct` 為第一次就對的位置數。
- `interval` 為距離上一次「打對」的毫秒數；回合第一鍵、`resume` 後第一鍵、前一鍵為錯誤時為 `None`。
- 一題打完自動換下一題（`next_prompt`）。`upcoming` 需要的下一題在需要時預先產生並保留，保證與之後實際出現的題相同。
- 回合結束條件：已過 `ROUND_SECONDS`，且剛打對的鍵完成了一個 `Group`。結束時 `Keystroke.round_done=True` 並設定 `summary`。回合結束後到 `next_round()` 之前，`submit` 一律回傳 `None`。
- `speed`：`wpm = correct / 5 / (seconds / 60)`；`kpm = correct / (seconds / 60)`；`seconds` 為 0 時 `speed = 0.0`。
- `weakest`：`progress.unlocked()` 中 `samples >= 5` 且 `accuracy < 1.0` 者，依 accuracy 由低到高取前 3；同分者 `interval_ms` 較慢者在前（`None` 視為最快）。
- 回合結束時呼叫一次 `progress.try_unlock(stats)`，結果放入 `summary.unlocked`。

- [ ] **Step 1: 寫失敗的測試**

```python
import random

from typefaster.core.adaptive.content import Progress
from typefaster.core.adaptive.generator import Prompt
from typefaster.core.adaptive.corpus import Group
from typefaster.core.adaptive.session import HARD_STOP_SECONDS, ROUND_SECONDS, AdaptiveSession
from typefaster.core.adaptive.stats import KeyStats


def _session(text: str = "as df", content_id: str = "english") -> AdaptiveSession:
    session = AdaptiveSession(content_id, KeyStats(), Progress(content_id), random.Random(7))
    targets = tuple(text)
    groups, start = [], 0
    for word in text.split(" "):
        length = len(word) + (1 if start + len(word) < len(targets) else 0)
        groups.append(Group(word, start, length))
        start += length
    session.prompt, session.position = Prompt("word", targets, tuple(groups)), 0
    return session


def test_clock_starts_on_the_first_key() -> None:
    session = _session()
    assert session.remaining(100.0) == ROUND_SECONDS
    session.submit("a", None, 100.0)
    assert session.remaining(110.0) == ROUND_SECONDS - 10.0


def test_wrong_key_stays_put_and_counts_once() -> None:
    session = _session()
    first = session.submit("x", None, 0.0)
    session.submit("y", None, 0.2)
    ok = session.submit("a", None, 0.4)
    assert (first.correct, first.target, first.typed_key_id) == (False, "a", "x")
    assert ok.correct and session.position == 1
    assert session.stats.samples("a") == 1 and session.stats.accuracy("a") == 0.0


def test_reaction_time_is_measured_between_correct_keys_only() -> None:
    session = _session()
    session.submit("a", None, 0.0)
    session.submit("s", None, 0.25)
    assert session.stats.interval_ms("a") is None
    assert session.stats.interval_ms("s") == 250.0


def test_same_hand_shift_is_wrong() -> None:
    session = _session("As")
    result = session.submit("A", "left_shift", 0.0)
    assert not result.correct and result.wrong_shift and session.position == 0
    assert session.submit("A", "right_shift", 0.3).correct


def test_non_single_characters_are_ignored() -> None:
    session = _session()
    for typed in ("", "ab", "Shift"):
        assert session.submit(typed, None, 0.0) is None
    assert session.position == 0 and session.remaining(50.0) == ROUND_SECONDS


def test_round_ends_at_the_first_word_boundary_after_sixty_seconds() -> None:
    session = _session("as df")
    session.submit("a", None, 0.0)
    assert not session.submit("s", None, 61.0).round_done      # mid-word
    done = session.submit(" ", None, 61.5)                      # finishes the group "as"
    assert done.round_done and session.summary is not None
    assert session.submit("d", None, 62.0) is None
    assert session.summary.total == 3 and session.summary.correct == 3
    assert session.summary.speed_unit == "wpm"
    assert abs(session.summary.speed - 3 / 5 / (61.5 / 60)) < 1e-6


def test_abandoned_round_is_force_ended() -> None:
    session = _session()
    session.submit("a", None, 0.0)
    assert session.expire(HARD_STOP_SECONDS - 1) is None
    summary = session.expire(HARD_STOP_SECONDS + 1)
    assert summary is not None and summary is session.summary and summary.total == 1


def test_pause_does_not_consume_time_or_pollute_reaction_time() -> None:
    session = _session()
    session.submit("a", None, 0.0)
    session.pause(10.0)
    session.resume(500.0)
    assert session.remaining(500.0) == ROUND_SECONDS - 10.0
    session.submit("s", None, 500.3)
    assert session.stats.interval_ms("s") is None


def test_upcoming_looks_past_the_end_of_the_prompt() -> None:
    session = _session("as")
    ahead = session.upcoming(5)
    assert ahead[:2] == ("a", "s") and len(ahead) == 5
    session.submit("a", None, 0.0)
    session.submit("s", None, 0.2)
    assert session.prompt.targets[:3] == ahead[2:5]


def test_zhuyin_is_matched_by_key_and_scored_in_keys_per_minute() -> None:
    session = _session("ㄇㄠ", "zhuyin")
    assert session.submit("a", None, 0.0).correct      # 'a' key types ㄇ
    session.submit("l", None, 30.0)
    summary = session.expire(HARD_STOP_SECONDS + 1)
    assert summary.speed_unit == "kpm"


def test_next_round_resets_the_clock_but_keeps_the_stats() -> None:
    session = _session()
    session.submit("a", None, 0.0)
    session.expire(HARD_STOP_SECONDS + 1)
    session.next_round()
    assert session.summary is None and session.remaining(999.0) == ROUND_SECONDS
    assert session.stats.samples("a") == 1
```

- [ ] **Step 2: 確認測試失敗** — Run: `PYTHONPATH=. $PY -m pytest tests/test_adaptive_session.py -q`，Expected: FAIL（ImportError）
- [ ] **Step 3: 實作 `session.py`**，依上方行為定值。
- [ ] **Step 4: 確認測試通過** — Expected: 11 passed
- [ ] **Step 5: Commit**（需使用者同意）— `feat(adaptive): timed rounds with first-attempt scoring`

---

### Task 6: 存檔與匯出

**Files:**
- Create: `typefaster/core/adaptive/store.py`
- Modify: `typefaster/core/adaptive/__init__.py`、`typefaster/core/__init__.py`、`pyproject.toml` 與 `typefaster.pyproject` 的檔案清單（加入六個新模組）
- Test: `tests/test_adaptive_store.py`

**Interfaces:**
- Consumes: `KeyStats`（Task 1）、`Progress`、`CONTENTS`（Task 2）、`RoundSummary`（Task 5）
- Produces:
  - `VERSION = 1`、`MAX_ROUNDS = 500`
  - `@dataclass class Profile: stats: dict[str, KeyStats]; progress: dict[str, Progress]; rounds: list[dict]; recovered: bool = False`（`stats`、`progress` 以 content id 為鍵，三種內容一律都有）
  - `load_profile(path: Path) -> Profile`
  - `save_profile(path: Path, profile: Profile) -> bool`
  - `record_round(profile: Profile, summary: RoundSummary, when: str) -> None`（`when` 為呼叫端給的 ISO 8601 字串）
  - `typefaster.core.adaptive` 匯出：`AdaptiveSession`、`CONTENTS`、`Group`、`KeyStats`、`Keystroke`、`Profile`、`Progress`、`Prompt`、`RoundSummary`、`get_content`、`load_profile`、`record_round`、`save_profile`、`stat_id`。`typefaster.core` 不重複匯出，只確認 `import typefaster.core.adaptive` 可用。

行為定值：

- 檔案不存在 → 全新 `Profile`，`recovered=False`。
- 檔案無法解析為 JSON、頂層不是物件、或 `version != VERSION` → 把原檔改名為 `<原檔名>.bak`（已存在則覆蓋），回傳全新 `Profile` 且 `recovered=True`。
- `progress` 的 `unlocked_count` 超出該內容 `order` 長度或為負 → 夾到合法範圍。
- `save_profile` 先寫到同目錄的暫存檔再 `os.replace`；必要時建立上層目錄；任何 `OSError` 回傳 `False`，不拋例外。
- `record_round` 附加 `{"when", "content", "seconds", "speed", "unit", "accuracy", "correct", "total"}`，超過 `MAX_ROUNDS` 時丟掉最舊的。

- [ ] **Step 1: 寫失敗的測試**

```python
import json

from typefaster.core.adaptive import CONTENTS, RoundSummary
from typefaster.core.adaptive.store import MAX_ROUNDS, VERSION, load_profile, record_round, save_profile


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
    assert again.rounds[0]["speed"] == 30.0 and again.rounds[0]["when"] == "2026-12-19T10:00:00"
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
    assert loaded.progress["english"].try_unlock(loaded.stats["english"]) is None
    assert len(loaded.progress["english"].unlocked()) == len(set(loaded.progress["english"].unlocked()))


def test_unwritable_location_reports_failure(tmp_path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    assert save_profile(blocker / "profile.json", load_profile(tmp_path / "p.json")) is False


def test_history_is_capped(tmp_path) -> None:
    profile = load_profile(tmp_path / "p.json")
    for index in range(MAX_ROUNDS + 5):
        record_round(profile, _summary(float(index)), "2026-12-19T10:00:00")
    assert len(profile.rounds) == MAX_ROUNDS and profile.rounds[0]["speed"] == 5.0
```

- [ ] **Step 2: 確認測試失敗** — Run: `PYTHONPATH=. $PY -m pytest tests/test_adaptive_store.py -q`，Expected: FAIL（ImportError）
- [ ] **Step 3: 實作 `store.py`，補上 `adaptive/__init__.py` 匯出，並把六個模組加入兩個專案檔的檔案清單。**
- [ ] **Step 4: 整包驗證**

Run: `PYTHONPATH=. $PY -m pytest -q`
Expected: 原有 31 項 + 本計畫 47 項，共 78 passed

Run: `$PY -m ruff check typefaster/core/adaptive tests`
Expected: `All checks passed!`

- [ ] **Step 5: Commit**（需使用者同意）— `feat(adaptive): profile persistence and package exports`

---

## 後續計畫（各自成文，本計畫完成後再寫）

2. 練習畫面：文字行、打錯回饋、狀態行、成績單、左上選單、移除分頁、存檔路徑（`QStandardPaths.AppDataLocation`）。使用本計畫的 `AdaptiveSession`、`Profile`。
3. 手的連續動畫：使用 `AdaptiveSession.upcoming()`。
4. 快捷鍵內容用的功能鍵排與方向鍵。
