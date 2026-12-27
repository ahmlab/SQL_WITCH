# Freedom, consequences and Rewind

Since sandbox v2 (plan §4.1, decision D10) the player may write any SQL the world allows:
`INSERT`, `UPDATE`, `DELETE`, `DROP`, `CREATE TABLE / VIEW / INDEX / TRIGGER`, `ALTER`,
transactions, `UNION`, recursive `WITH`. The world reacts, and there is always a way back.

## What is still refused, and why

Only what would hurt the program, never the world (`magic/guard.py`):

| Refused | Why |
|---|---|
| `ATTACH`, `DETACH` | they reach files outside the battle's database |
| `VACUUM`, most `PRAGMA`s | they act on the database file itself; `table_info`, `table_list`, `index_list`, `index_info` and `foreign_key_list` are allowed |
| `random()`, `randomblob()`, `zeroblob()`, `load_extension()` and any function not on the list | chance comes from the battle's random generator only (same seed, same fight); blobs fill memory |
| two statements in one cast | except one `BEGIN … COMMIT` (or `ROLLBACK`) block |
| a query over 50 ms, over 10 MB of data, or too deep | the game must never freeze |
| a string in a `SELECT` list (`SELECT 'Ember'`) | the forgery ward: spell names are read from tables, not typed |

A transaction left open at the end of a cast is rolled back, and the Grimoire says so: a
snapshot cannot be taken while one is open.

## Slips the Grimoire can name (`magic/diagnose.py`)

A refused or empty query is a lesson only if the player can see what to change. For the
slips every beginner makes, the Grimoire names the spot and keeps the query on the page, cursor
there; a miscast never costs the turn or mana:

| The player wrote | What SQLite did | What the Grimoire says |
|---|---|---|
| `element = 'Tide` | could not read it (open quote) | the quote after Tide is never closed (cursor at the end) |
| `element = Tide` | looked for a column called Tide | do you mean the text 'Tide'? (cursor on Tide) |
| `element = 'storm'` | returned nothing | no row has 'storm', but one has 'Storm' (or the values that exist) |
| `SELECT name weakness` | renamed name to weakness | a comma is missing: `name, weakness` |

The words are `miscast.unclosed_quote`, `miscast.bare_text`, `miscast.no_column` and
`grimoire.note.*` in `data/i18n/en.json`. The tutorial uses the same diagnosis: it names the
columns a lesson still misses and praises a page that fit instead of calling it an overflow
(`cast_success_fit`, `coach_missing`, `coach_comma` in `data/story/tutorial.script`).

## What the world does about it

After every query, `magic/world.py` compares the database with what it was and with what a fight
needs (`data/world.json`), and classifies it:

- **intact**: nothing the player did changed the world;
- **altered**: data changed (a spell inserted, an item updated);
- **damaged**: something the fight needs is gone, empty or unreadable; the fight goes on, wounded;
- **broken**: the witch's or the foe's row is gone; the engine cannot go on. Ada gets one more turn
  to rewind; otherwise the fight ends in **confusion** (no winner, no reward, the Codex page on
  backups).

Then `data/reactions.json` decides who speaks and what happens. Every entry is one rule:

```json
{"id": "drop_spells",
 "when": {"table": "spells", "change": "dropped", "actor": "player"},
 "speaker": "foe", "line_key": "reaction.drop_spells", "effect": "foe_rages", "cooldown": 99}
```

- `when.change` is one of: `dropped`, `emptied`, `created`, `rows_added`, `rows_removed`,
  `rows_changed`, `columns_changed`, `became_view`, a need's change from `world.json`
  (`foe_row_removed`, `witch_row_removed`, `unreadable`), a statement verb (`insert`, `update`,
  `delete`), or for whole casts `committed`, `transaction_left_open`, `rollback_no_transaction`,
  `commit_no_transaction`, `rewind`.
- `effect` is one of: `none`, `foe_rages` (the foe hits `rage_multiplier` times harder until the
  world is rewound), `foe_forgets` (it stares at an empty book), `fight_ends_confused`, `refuse`
  (the query is undone and refused with the line: used for the witch's own row),
  `forget_chart` (every element hits normally), `codex_unlock` (with `page`).
- `line_key` is a key in `data/i18n/en.json` (and the other languages): the text lives there.
- `cooldown` is in rounds; `99` means once per fight.

**To add a reaction:** add an entry here and its line under `reaction` in `data/i18n/en.json`.

Some protections are rules of the engine, not reactions: a spell's cost and power are never read
as negative (no MP from a spell that costs -100), a row whose numbers are not numbers is not a
spell, HP and MP are owned by the engine (`UPDATE witch SET hp = 999` is corrected after the
query), and a name used twice across the tables is refused in character.

## Tricks: breaking a guardian with knowledge

`data/tricks.json` lists the tricks the game recognises and rewards (a Codex "Trickster" page, an
achievement). Today: replacing `foe_spells` with a view the foe then reads, and reading the foe's
own query out of `query_log`. A break that is not a known trick still ends in confusion; read the
playtests' `query_log` to find new ones, then add them (each needs a small recogniser function
in `magic/world.py`).

## Rewind (F6)

Before each of the player's queries the battle database is copied (SQLite's backup API: about
0.1 ms, schema included) with the battle state. F6 lists those snapshots ("turn 3: you dropped
spells"); choosing one restores the database and the state, costs the turn, is written to
`query_log`, and the guardian comments. The 20 most recent are kept (`snapshots_kept`). The
tutorial has no Rewind: it puts the world back after every query on its own.

## The Codex (`story/codex.py`, `data/codex.json`)

Nothing is locked any more. The first time a technique is used, by the player or demonstrated by
a guardian, its page unlocks: the explanation and the SQLite / PostgreSQL / MySQL note (catalog
keys `codex.page.<id>.title`, `.text`, `.dialects`), the guardian's example and the player's own
first query. If the player already used a guardian's technique, the guardian acknowledges it
instead of teaching it. **To add a page:** add its id to `order` in `data/codex.json` and its three
lines to the catalog.

The Codex page (`engine/codex_page.py`) lists every page; it opens on the newest, UP/DOWN
choose, LEFT/RIGHT read further down a long page, typing filters by a word, ESC or F8 closes.
Each page shows what the technique does, the guardian's query that showed it and the player's
own first query with it.

**The learning record** (`story/learning.py`) is shown on each Codex page: *seen* (a guardian
used it), *used with help* (a carved template, the Grimoire's F5 query or an Automaton draft
cast unedited, a hint after a wrong answer, an answer shown), *on your own* (a blank page, no
answer shown, and it did something) and *applied* (the guardian's proof at the notice board,
solved alone on new data and explained at the first go; docs/PRACTICE.md). Applied earns
the learning medal, a gold star in the Codex list. It lives in the save (`story["learning"]`),
never leaves the computer, and only rises.

Under the level, the page shows the practice record (`story["learning_record"]`): answers handed
in and right, the last mistake the player got past (`codex.fixed.*`), and how many times the
technique was remembered on another day. A technique solved alone comes back to the top of the
notice board as "do you remember?" after 1, 3, 7 and then 21 days; `review_days` in
`data/learning.json` changes the waits. An answer shown today counts as help until tomorrow.

## Scrolls (F7, `magic/spellbook.py`, `data/spellbook.json`)

A query that succeeded `threshold` (3) times can be saved with F7. A Scroll is a real view,
`CREATE VIEW scroll_<name> AS <query>`, so it is cast as `SELECT * FROM scroll_<name>`, through
the normal pipeline. Scrolls belong to the player: they are recreated in every fight and after a
Rewind. Renaming and deleting exist in code; parameters (`{foe}`) are a later step.

## The turn lock

The book is closed outside the player's turn: the left page shows why ("it is Asterisk Slime's
turn"), and keys pressed then are dropped with a soft sound, never saved for later.
