# Programmer Curriculum

> **2026-12-19 更新：** 課程現在只保留「編輯器快捷鍵」一課，其餘三課已由自適應練習取代：「準確度優先」一課移除，「程式符號」改為自適應練習的「程式符號」內容，「清楚地請 AI 協助」的句子併入英文句子語料。詳見
> [自適應練習設計文件](superpowers/specs/2026-12-19-adaptive-practice-ux-design.md)。以下內容為原始四課設計，僅供參考。

## Goal

Add a guided course for a beginning programmer without replacing the existing
English, Zhuyin, and mixed free-practice modes. The course trains accuracy
before speed, programming punctuation, high-leverage editor shortcuts, and a
small structure for asking an AI coding assistant for help.

## Modules and seam

`typefaster.core.programmer_training` owns the versioned curriculum, progress,
attempt scoring, lesson completion, and coaching text. Its public interface is
`ProgrammerTrainingSession.select_lesson()`, `attempt()`, and `snapshot()`.
Both the GUI and tests use that same seam.

The GUI remains an adapter. It converts a Qt key event into either one text
character or a canonical shortcut such as `Ctrl+Shift+F`, then renders the
returned snapshot. It does not decide lesson order, passing accuracy, or
whether an attempt advances.

## Data flow

```text
Qt key event
  -> text character or canonical shortcut
  -> ProgrammerTrainingSession.attempt()
  -> immutable attempt + snapshot
  -> target, progress, accuracy, and coaching in the GUI
```

## Curriculum

1. **Accuracy first**: home-row patterns and short words. The learner is told
   to slow down and keep eyes on the screen; WPM is intentionally absent.
2. **Programming symbols**: `() [] {} : , . _ - = + / \\ " ' < >`, followed by
   short Python-shaped examples.
3. **Editor shortcuts**: `Ctrl+F`, `Ctrl+P`, `F12`, `Shift+F12`, `Ctrl+/`,
   `Ctrl+Z`, `Ctrl+Shift+F`, `Alt+Up`, `Alt+Down`, and `Ctrl+D`.
4. **Ask AI clearly**: copy a compact problem report using Goal, Observed,
   Expected, Constraints, Evidence, and a request to explain the call path
   before editing.

Each lesson targets at least 97% accuracy. A completed lesson below that mark
is reported as needing another careful pass; it is not treated as failure or
used to pressure the learner to type faster.

## Offline acceptance

- Core tests verify lesson order/content, correct and incorrect advancement,
  accuracy coaching, shortcut normalization, and completion thresholds.
- A headless GUI test verifies that the Programmer mode can select lessons and
  render session state through the public seam.
- No network service, account, external editor, or system-wide shortcut is
  invoked by the course.
