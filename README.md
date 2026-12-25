# SQL Witch

A turn-based pixel-art RPG where your queries are spells.

Ada, a data analyst convinced that SQL is busywork, dies at her desk and wakes up in the
Kingdom of Codd, a world that is literally a relational database. Magic is querying: every
attack is a real SQLite query run against the living tables of the world, and the enemies
answer with their own real SQL.

This build plays the **whole story road**, Acts 1 to 3, and every region has its practice
puzzles at the Hearth and two minor encounters on its road: title screen, the intro story, a hands-on **tutorial**
against a Training Dummy, a battle against the **Asterisk Slime** (who teaches `LIMIT`), then the Filter Keep and a battle against
**Sir Wherewell, Knight of the Filter** (who teaches `WHERE`), then the Scattered Library and
the **Sorting Sage** (who teaches `ORDER BY`: it feels a page only in the order of its own last
query), then the Twin Archives and the **Twin Archivists** (who teach `JOIN`: only the element
their two ledgers agree on reaches them), then the Barracks of Echoes and **Count Aggregor** (who
teaches `GROUP BY` and `HAVING`: every company big enough flies a banner that shields him), then
the Crypt and the **Nested Lich** (who teaches subqueries: only the spells its rule lets through,
a value inside a value, reach it), and the end of Act 1. From the Crossroads the road goes on
through Act 2 (Gravesend, the Scriptorium, Hoardmoor and the Drafting Halls in the order the
player picks, then the Clocktower) and Act 3 (the Foundry and the Null Sea), to an ending, with
win/lose screens. Any guardian is playable directly with `--start <key>`.

Every guardian is a rule-based AI (no machine learning): perception, a state machine written
with `match`/`case`, goal-driven behaviour and steering behaviours. See
[`docs/AI.md`](docs/AI.md) for how each requirement maps to the code.

## The rules in one minute

- Write a `SELECT`. Every result row that contains the name of a spell Ada knows **casts it**.
  A combatant's name in the same row picks the target.
- **The Rule of the Page:** the Grimoire's page shows only **4 rows** and about 36 characters
  (fewer when Ada is tired; against the Slime it holds 2, then 4, then 1 row, turn by turn).
  You pay MP for every spell your query summons, but only the rows you can read take effect.
  `SELECT * FROM spells` casts four spells and burns the rest of your mana in the margin.
- A query that returns no spell names is a **free look** (3 per turn): scry before you cast.
- Power, cost and element always come from the tables. `SELECT name, 9999 AS power` changes nothing.
- **Any SQL works.** `INSERT`, `DROP`, `CREATE VIEW`, triggers, transactions: the world reacts
  in character (drop your own spells and the Slime laughs and hits harder). **F6 rewinds** the
  world to before any of your queries, at the cost of a turn. Details: [`docs/FREEDOM.md`](docs/FREEDOM.md).
- Nothing is locked. Each guardian casts first and demonstrates its technique (`LIMIT`,
  `WHERE`); the first time you or a guardian use a technique, its page opens in the **Codex**.
- A query you cast well three times can be saved as a **Scroll** (F7): a real SQL view.
- Sir Wherewell's Ward of Relevance turns aside every spell that is not super-effective
  against him. Scry him (`SELECT * FROM enemies`), then filter for his weakness.

The full design is in [`docs/plan/SQL_Witch_Design_Document.pdf`](docs/plan/), the roadmap in [`docs/plan/00_MASTER_PLAN.md`](docs/plan/00_MASTER_PLAN.md), and the
sprite brief in [`docs/SPRITES.md`](docs/SPRITES.md).

## Install

```bash
conda env create -f environment.yml
```

```bash
conda activate sql-witch
```

Python 3.12 or newer. The game itself needs `pygame-ce`, `sqlglot` and `babel` (each
language's plural rules); the tests need `pytest`. `pip install -r requirements.txt` installs
all of them, and the optional tools (OpenCC for Traditional Chinese, the evaluation report).

## Play

In a window (keyboard only):

```bash
python main.py
```

| Option | Meaning |
|---|---|
| `--seed N` | Replay exactly the same battle. The seed is printed at start and shown on the result screen. |
| `--scale K` | Window size as a multiple of 320 × 180 (default: the largest that fits your screen). |
| `--start tutorial` | The default: intro, then the tutorial, then the Slime. |
| `--start slime` | Skip the tutorial: the intro leads straight to the Slime. |
| `--start knight` | Start the story at the second guardian (with `LIMIT` already learned). |
| `--save-dir FOLDER` | Keep profiles, saves and settings in this folder (default: your user data folder, see `docs/SAVES.md`). |
| `--skip-creator` | New games skip the character creator (tests). |
| `--locale es` | Play in another language: `es`, `zh-Hans`, `zh-Hant` (drafts awaiting review), or `qps`, the pseudo-locale for testing. |

| Key | Action |
|---|---|
| `Enter` | Title and dialogue: continue (hold it to type faster). In battle, when the Grimoire or a guardian speaks: show the whole line, then close it (the battle waits for you). In the editor: new line. |
| `L` | Title: next language. Dialogue: the log of everything said. |
| `P` | Outside battles: pause (save to a slot, settings, statistics, back to the title). |
| `F8` | The Codex: every technique you have used or seen. |
| `A` / hold `Ctrl` | Dialogue: auto-advance / skip. |
| `Ctrl+Enter` | Cast the query (also fast-forwards the battle narration). |
| `Tab` or `→` | Accept the shaded suggestion after the cursor: the rest of a word (`SE` → `SELECT`) or the next piece of the query (`SELECT` → `name` → `FROM spells`). |
| `Up` / `Down` | Previous / next query in the history (from the first / last line). |
| `Ctrl+L` | Clear the query. |
| Hold `Backspace` / arrows | Keep deleting / moving. `Ctrl+Backspace` deletes a word, `Ctrl+←/→` jump a word. |
| `Shift+←/→` or mouse wheel | Scroll the result page sideways to read columns past the edge (looking only). |
| `F4` or click **TABLES** | Every table and its columns; click a name to write it in the query. |
| `F3` or click **? GUIDE** | The spell guide: how to write a query, how to read a table, ready-made queries to try (Enter writes one on the page) and the runes. |
| `F6` | Rewind: the snapshots of this fight; ENTER turns the world back (costs the turn). |
| `F7` | Save the last query as a Scroll (after three successful casts of it). |
| `F1` | Debug overlay: what the Slime's brain decided and why. |
| `F2` | Mute / unmute sound and music. |
| `F5` | In a fight: the Grimoire's advice, what suits you now and why, with the exact query; `F5` again or `TAB` writes it in the editor, you cast it (docs/ADVICE.md). |
| `F5` or click **READY** | Tutorial: leave free practice for the first guardian. |
| `Esc` | Skip the intro; skip the tutorial (it asks first); quit from the title or result screen. |

In the terminal, no pygame needed. It plays the same battle with the same rules:

```bash
python -m sim.play_cli --seed 7
```

Add `--foe knight` to fight Sir Wherewell instead.

Type a query and press Enter. `:help`, `:why` (the Slime's reasoning), `:schema`, `:quit`.

## New to SQL?

Just play: after the intro, the Grimoire walks you through your first queries against a
Training Dummy that cannot hurt you (3 to 5 minutes, no way to lose).

| Lesson | The Grimoire shows it, then you write it | What you learn |
|---|---|---|
| LOOK | `SELECT * FROM enemies` | A query asks a table for rows; one row is one creature. |
| CHOOSE | `SELECT name, weakness FROM enemies` | Ask only for the columns you need: the page is narrow. |
| READ | `SELECT element, power, mp_cost FROM spells` | Looking is free; read before you act. |
| CAST | `SELECT name FROM spells` | A spell's name casts it, and the Rule of the Page has a price. |
| PLAY | anything | Free practice with three small quests, then READY. |

Help fades as you go: lesson 1 offers the whole query faded (TAB, then CTRL+ENTER), lesson 2
only the keywords, lesson 3 a hint line, lesson 4 nothing. If you get stuck, the help comes
back on its own. Any query that does the job passes, not only the one shown.
The wording lives in `data/story/tutorial.script` and its structure in `data/tutorial.json` (see [`docs/TUTORIAL.md`](docs/TUTORIAL.md)).
Every other line of dialogue is in `data/story/*.script`; how to write them, pace them and add hints: [`docs/WRITING.md`](docs/WRITING.md).

In battle, press **F3** (or click **? GUIDE**, top right). The guide explains what a query
is, what each table holds, how to read a result, and lists queries you can try right now,
each marked as a free LOOK or a CAST. Its text lives in `data/guide.json`.

## Languages

English, Spanish, Simplified and Traditional Chinese are in the game today (the last three
as machine drafts waiting for a native reviewer); the other EU languages and Indonesian are
listed and their plural rules tested, waiting for translators. SQL keywords, table and column
names, spell and item names stay in English everywhere: that is the SQL you will use for real.
How to translate, review and test: [`docs/LOCALISATION.md`](docs/LOCALISATION.md).

## Sound and music

All sounds live in [`assets/audio/`](assets/audio/), and
[`assets/audio/sounds.json`](assets/audio/sounds.json) says which file plays for each event
(damage, HP/MP bars going down or up, casting, fizzling, the battle music...). Swap in your own
files by editing that JSON; see [`assets/audio/README.md`](assets/audio/README.md). The
sound effects are chiptunes made by `python -m tools.make_sounds`.

The music is five medieval battle themes and a danger theme, made by
`python -m tools.make_music` (lute, harp, recorder, shawm, fiddle, hurdy-gurdy, drums and
bells, all synthesised). Each fight picks one of its themes; when Ada's HP bar drops below a
quarter the music cross-fades to **Last Candle**, and back when she recovers. Score sheets and
the rules behind them: [`docs/MUSIC.md`](docs/MUSIC.md).

## Tests

```bash
pytest -q
```

The suite covers the casting contract, the exploits (forged names, cross-join bombs,
duplicates, locked runes), the sandbox, the battle rules, the Slime's brain, the terminal game
and the window scenes. Engine tests run headless through SDL's dummy drivers.

## Project layout

| Path | What lives there |
|---|---|
| `main.py` | Entry point: arguments, fixed 60 Hz timestep, scene manager. |
| `magic/` | The SQL layer and the rules. **Never imports pygame.** |
| `magic/db.py` | Builds the in-memory battle database from `data/`. |
| `magic/guard.py` | Sandbox v2: statement splitting and kinds, forgery ward, program-safety limits. |
| `magic/cast.py` | Page split and the casting contract. |
| `magic/rules.py` | Damage, type chart, MP, end of round (pure Python). |
| `magic/battle.py` | Round and turn order, shared by the window and the terminal. |
| `magic/world.py` | Snapshots, Rewind, the integrity check, reactions and tricks. |
| `magic/spellbook.py` | Scrolls: saved queries as SQL views. |
| `story/codex.py` | The Codex: the techniques the player has used or seen. |
| `story/script.py` | The screenplay format of `data/story/*.script`: parser, conditions, runner. |
| `story/pacing.py` | The typewriter: time-based pacing per speaker and language, voices, box styles. |
| `story/hints.py` | The Hint Director: who speaks up when the player is stuck, and what they say. |
| `story/scenes.py` | Script lines as story-scene records (backdrop, Ada's sleepiness, who is on stage). |
| `save/` | Profiles, slots and the autosave, settings, statistics, opt-in telemetry (`docs/SAVES.md`). |
| `engine/menus.py`, `engine/settings.py`, `engine/stats.py` | Title menu, first launch, load, pause, credits; settings applied live; the statistics screen. |
| `i18n/` | The text catalogs (`data/i18n/`), ICU plurals and gender, text width and wrapping, the qps pseudo-locale, overflow checks. |
| `engine/fonts.py` | The font service: pixel letters, composed accents, Unifont for Chinese, Greek and Cyrillic. |
| `tools/translate.py`, `tools/i18n_report.py` | Translation drafts and review marks; coverage, overflow and gender reports. |
| `magic/tutorial.py` | The tutorial's lessons: pass conditions, coaching, hint ladder (no pygame). |
| `ai/` | Foe brains and their SQL styles. **Never imports pygame.** |
| `ai/perception.py` | What a guardian senses each turn, and its memory of Ada's casts. |
| `ai/goals.py` | Goal-driven behaviour: atomic and composite goals, the Think arbitrator. |
| `ai/steering.py` | Steering behaviours: seek, flee, arrive, pursue, evade, wander. |
| `ai/guardian.py` | The turn loop every guardian shares: perceive, mode, think, act, move. |
| `ai/fsm.py` | The Asterisk Slime: a probabilistic state machine driving simple goals. |
| `ai/knight.py` | Sir Wherewell: stance machine and six goal plans. |
| `ai/styles.py` | Turns an intent into SQL: the Slime's `SELECT *`, the Knight's precise `WHERE`. |
| `ai/roster.py` | The guardians in order, with their level, runes, brain and style. |
| `ai/dummy.py` | The tutorial's Training Dummy: a brain that stands still. |
| `engine/` | Everything that touches pygame: rendering, editor, Grimoire, scenes, audio. |
| `engine/dialogue.py` | Text boxes: wrapping (Latin and CJK), typed text with effects, portraits, the log. |
| `engine/tutorial_scene.py` | The tutorial on screen: a battle scene with a Grimoire that teaches. |
| `engine/ada_anim.py` | Ada's animation from her one sprite, moved row by row: breathing, typing, casting, hit, hurt, fainting. |
| `assets/audio/` | Sound effects, battle music and `sounds.json`. |
| `tools/make_sounds.py` | Generates the chiptune sound effects. |
| `tools/make_music.py` | Generates the battle music and the danger theme (see `docs/MUSIC.md`). |
| `sim/play_cli.py` | The terminal battle. |
| `data/` | CSV game data, dialogue and the tutorial script (see `data/README.md`). |
| `tests/` | pytest suite. |

A foe's brain only chooses an *intent*. The style layer writes it as SQL, the intent is thrown
away, and the query goes through exactly the same pipeline as the player's. Damage can only
come from the rows the query really returns.
