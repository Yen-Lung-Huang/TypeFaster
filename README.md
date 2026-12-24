# TypeFaster

TypeFaster is a keyboard typing practice program with adaptive English, Zhuyin,
and code-symbol practice, plus an editor-shortcut drill.

The interface is a PySide6 (Qt) GUI. The typing logic lives in `typefaster/core`
and has no Qt dependency.

## Windows program

Every push is tested and built on GitHub. Open the latest run of
[Tests and Windows build](https://github.com/Yen-Lung-Huang/TypeFaster/actions),
download the `TypeFaster-windows` artifact (GitHub sign-in required), unzip it
and double-click `TypeFaster.exe`; Python is not needed. The file is not signed,
so Windows may ask for confirmation the first time.

To build it yourself, run `python -m pip install pyinstaller` once and then
`pyinstaller packaging/typefaster.spec`. The result is `dist/TypeFaster.exe`.

## Create the named Conda environment

```powershell
conda env create -f environment.yml
conda activate typefaster
```

The project intentionally uses the named `typefaster` Conda environment rather
than a project-local `.venv`, so daily use is always:

```powershell
conda activate typefaster
cd D:\Code\TypeFaster
python run_gui.py
```

You can also launch it as a module:

```powershell
python -m typefaster
```

## How practice works

Practice runs in 60-second rounds. The clock starts on your first key; a round
ends at the first word boundary after 60 seconds (or at 75 seconds if you stop
typing). You must press the right key
to move on, and only the first press at each position is scored.

Each content starts with a small set of keys and unlocks one more when every
unlocked key has at least 20 samples at 95% accuracy and is reached within
600 ms on average (about 20 WPM). Keys that are accurate but still slow are
marked on the round card. Gaps from two to five seconds count as two seconds,
and gaps of five seconds or more are treated as idle time.

If you can already type, press `F5` for a placement test of at most two
minutes. It works through the unlock order, stops when it gets too hard, and
opens the keys you know; a key you missed is opened but still has to be
practised. `Esc` leaves the test. It never locks a key again.

Once every key is open the target rises step by step: 400, 300, 240, 200 and
150 ms per key (30, 40, 50, 60 and 80 WPM). The next step comes when 90% of the
keys meet the current one at 95% accuracy.

Prompts grow from key drills to words, sentences and passages as more keys
open up, and are chosen to give you the practice you need most:

- keys you are slow or inaccurate on, and keys you have only just unlocked;
- transitions between two keys that you fumble or take long over;
- keys you have not practised for a while: each key has a review interval
  that doubles (up to 60 days) when you still get it right after the wait and
  halves when you do not. Early practice leaves the next review date unchanged;
- sentences near the length you type in about ten seconds, so they get longer
  as you get faster;
- lines you have not just seen: recently shown lines are held back.

- **英文** — home row first, then letters by frequency, punctuation, capitals,
  digits and a few more symbols.
- **注音** — typed as Zhuyin symbol sequences (no IME); the first tone is the
  space bar and is shown as `ˉ` above the character.
- **程式符號** — letters, digits and `;` from the start; brackets, quotes and
  operators are unlocked one by one, capitals last.
- **自訂文字** — your own English text or code, line by line, continuing where
  you stopped. Curly quotes, dashes and tabs become plain keys, indentation is
  dropped, and lines with characters no single key types are skipped.
- **編輯器快捷鍵** — 30 VS Code chords. The first run teaches ten; later runs of
  twelve favour the ones you miss, are slow at or have not seen for a while,
  and add up to three new ones when 80% of the answers are right. TypeFaster
  captures the chords for scoring; it does not execute them.

A wrong key turns red on the keyboard while the right key stays lit (unless the
hand guide is off, which also hides the lit key), the
current character shakes, and a line says which key you hit and which finger
the right one belongs to. When a round ends, a card shows speed and accuracy,
the change from the previous round and your best, a trend line of the last 20
rounds, a keyboard heat map, your weakest keys and any newly unlocked key.
Press `Enter` for the next round.

The progress page (`F6`) shows speed over all saved rounds, the state of every
key, the keys due for review today, and how many days in a row you practised.
The last 500 rounds are kept.

Progress and settings are saved to `profile.json` in the per-user application
data folder (on Windows, `%APPDATA%\TypeFaster`). A file that cannot be read
is kept as `profile.json.bak` and practice starts fresh.

Run the offline tests with:

```powershell
conda activate typefaster
$env:QT_QPA_PLATFORM = "offscreen"
python -m pytest -q
```

## Qt Creator

Open `pyproject.toml` from Qt Creator. The project includes a
`[tool.pyside6-project]` file list so Qt Creator and `pyside6-project` can see
the Python sources.

If your Qt Creator/PySide6 setup is older and does not recognize
`pyproject.toml`, open `typefaster.pyproject` instead.

The current GUI draws the keyboard and translucent hands with a custom QWidget,
so Qt Creator's visual Designer is still useful for future dialogs/settings
pages, but the main keyboard canvas is intentionally code-driven.

## Controls

- `Esc`: close the menu or page, leave the placement test, or exit
- `F1`: hand guide on / auto-fade / off (practice screens, menu closed)
- `F2`: key labels auto / English / Zhuyin / both (same)
- `F3`: light or dark theme
- `F5`: placement test (English, Zhuyin and code)
- `F6`: progress page
- `F4` or the top-left button: open the menu (practice content, key labels,
  hand guide, dark mode, and the pages above). The clock is paused while it is open.

The hand guide is a pair of articulated hands (`typefaster/gui/hand3d.py`):
a rigged 3D hand model scaled to the on-screen key pitch, with fingertips
placed on keys by inverse kinematics and the mesh drawn from above as a
translucent fill with a pale edge line, fading out at the wrist. The key to
press is lit in the colour of the finger that owns it; the hands themselves are
not tinted.

The hands move continuously (`typefaster/gui/hand_motion.py`): they are told
the next few keys, so a finger is already on its way before its key comes up,
the palm drifts with the text instead of returning to rest, and every fingertip
follows its target on a critically damped spring. With "auto-fade" the guide
disappears for keys you have mastered and returns after a mistake. It is a
typing guide, not camera-based hand tracking.

The hand models (`typefaster/gui/assets/hands/*.glb`) are the `generic-hand`
assets from the WebXR Input Profiles project, used under the MIT licence
(`typefaster/gui/assets/hands/LICENSE.md`).
Space presses both thumbs; shifted characters light the target key and the
opposite-hand Shift key together.

Shifted characters must be typed with the Shift key on the opposite hand from
the letter. Holding the same-hand Shift is reported and does not advance.

The `F` and `J` keys include small tactile ridge markers, matching the home-row
bumps on physical keyboards.
