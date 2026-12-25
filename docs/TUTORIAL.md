# The tutorial: how it works and how to change it

The tutorial is a fight against the Training Dummy, who cannot hurt anyone. It teaches four
lessons, then a short free practice, then sends the player to the first guardian.

| Lesson | The query shown | What it teaches |
|---|---|---|
| LOOK | `SELECT * FROM enemies` | A query asks a table for rows; one row is one creature. |
| CHOOSE | `SELECT name, weakness FROM enemies` | Ask only for the columns you need: the page is narrow. |
| READ | `SELECT element, power, mp_cost FROM spells` | Looking is free; read before you act. |
| CAST | `SELECT name FROM spells` | A spell's name casts it, and the Rule of the Page has a price. |
| PLAY | anything | Free practice with three small quests, then READY (F5). |

## Where things live

- **`data/tutorial.json`**: the structure. For each lesson: its `example`, the `task` (what is
  written faded in the editor), the `goal` the player's query must meet (`look`, `from`,
  `visible` columns, a cast), what the Grimoire points at after each step (`point`:
  `row:0`, `header`, `cell:weakness:0`, `mp_bar`, `cast_rows`, ...), and how much help the
  editor gives (`ghost`: the full query, only keywords, or nothing).
- **`data/story/tutorial.script`**: every word. Nodes are named `<lesson>_<part>` (`intro`,
  `demo_after`, `task`, `restate`, `off_goal`, `success`), plus `coach_<name>` for the
  Grimoire's corrections. `{rows}`, `{cast}`, `{lost}`, `{page}`, `{mp_before}`, `{mp_after}`
  are filled in from the real result; `{missing}`, `{column}` and `{alias}` from what the player
  wrote. A line next to a faded query must fit one line of 46 characters (a test checks it).
- **`magic/tutorial.py`**: the logic (no pygame). It judges what the player did, not whether
  they typed the example: any query that meets the goal passes.

## What the Grimoire answers (the audit's fixes)

- **A slip it can name keeps the query.** An unclosed quote, a bare word where a text was
  meant (`element = Tide`) or a column that does not exist: the query stays in the editor,
  the cursor goes to the spot, the Grimoire says what to fix (`coach_repair`) and nothing is
  counted against the player (`REPAIRABLE` in `magic/tutorial.py`).
- **It names what is missing.** In READ the goal is element, power and mp_cost; with only
  some of them the Grimoire says which are missing (`coach_missing`). A missing comma
  (`SELECT name weakness`, read by SQL as a column renamed) is named too (`coach_comma`).
- **It only talks about an overflow that happened.** The CAST lesson has two success lines:
  `cast_success` when rows fell off the page and `cast_success_fit` when they all fit.

## Changing it

1. Change the words in `data/story/tutorial.script`; keep the node names.
2. Change what a lesson asks for in `data/tutorial.json` (`goal`), and its pointer (`point`).
3. Run `python -m pytest -q tests/test_tutorial_logic.py tests/test_tutorial_scene.py`.
4. New player-visible words also go to the other languages: see `docs/LOCALISATION.md`.
