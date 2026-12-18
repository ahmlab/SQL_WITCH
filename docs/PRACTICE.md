# Practice between guardians

Guardians are lessons; practice is everything between them (plan §5.3, prompt 08 §4). All of it
is checked by the *result* of the player's query, never by its text, so any query that reaches
the answer is right. Code: `magic/practice.py` (rules), `engine/practice.py` (the notice board
and the puzzle desk), `ai/scripted.py` and `engine/encounter.py` (minor encounters),
`tools/check_concepts.py` (the concept map).

## Puzzles (`data/puzzles/<region>.json`)

A region file has shared `tables` (inline `columns` and `rows`, or a `csv` in
`data/puzzles/tables/`) and a list of `puzzles`. Each puzzle:

| field | meaning |
|---|---|
| `id`, `kind` | scrying, riddle, cloze, request, golf or quest |
| `concept` | the technique it exercises (an id of `data/concepts.json`) |
| `tables` | which shared tables it can read |
| `reference` | the puzzle's own query: its result is the answer |
| `goal` | `value` (the first cell), `set` with `key` (exactly those values of that column), `sequence` with `key` (those values in the same order: the Library's ORDER BY puzzles, where the order is the answer), `contains` with `key` and `costs` (query golf: the result must hold them), `after` with `check` (a write puzzle, below) |
| `template` | cloze only: the carved query with one `____`; the player writes only the blank |
| `draft` | what the editor starts with |
| `speaker`, `hints`, `reveal_after`, `reward` | who asks; how many hint keys; after how many wrong answers the reference is shown; coins and items paid on the first solve |

Text lives in `data/i18n/en.json`: `practice.<id>.title`, `.prompt`, `.hint.1`, `.hint.2`,
`.done`. A wrong answer costs `rise.wrong_answer` Fatigue (`data/fatigue.json`) and shows the
next hint; nothing ever blocks the way (after `reveal_after` wrong answers the answer is shown).

**Query golf** scores the rows returned and the MP they would cost (every row naming a spell of
the `costs` table pays its `mp_cost`); the companion's `reference` is par, and it is shown
afterwards and recorded in the Codex. It never measures time or keystrokes.

**Write puzzles** (`goal.type` `after`, the Act 2 regions): the answer may write (INSERT,
UPDATE, DELETE, one transaction block, a view). It runs through the guard on a fresh copy of the
tables, then `goal.check` (a SELECT) reads the world it left; the `reference` runs on another
copy, and the two worlds must read the same, rows in any order. So any write that leaves the
right world is right, a write that touches one row too many is not, and the desk shows the
player what `check` reads afterwards. Every other goal still refuses writes ("practice is for
reading"). The guard's limits stay: one statement (or one transaction block), no ATTACH, no
VACUUM.

In the Foundry the `draft` of every puzzle is one the Automaton wrote, with exactly one slip of
the kinds it makes (a wrong value, `>` for `>=`, the wrong column, a missing `ON`, a `LIMIT` one
row short): the puzzle is to read it against the request and fix it.

**Quests** are the Hearth's notice board: three per region, with rewards.

**The Dummy's board** (`data/puzzles/dummy_board.json`): every day a seeded table of crates and
one goal from `templates` (the question is `practice.board.<id>`). No stakes, no Fatigue.

## Minor encounters (`data/encounters/<region>.json`)

One- or two-round fights on the full battle pipeline, each tagged with a `concept`. A foe has a
row in `data/foes.csv` and spells in `data/foe_spells.csv`; `pattern` is the SQL it casts, turn
by turn; `rounds` is how long before it scatters; `rules` are its lesson (`overflow_heals`,
`overflow_hurts`: what spills off the page feeds it or hurts the witch; `disorder_shield` and
`whim`, the Library's order; `twin_ward`, the Archives' join; `banner_shield` and `quorum`,
the Barracks' count; `lich_ward`, the Crypt's rule; `relevance_ward`, the Keep's: the foe starts behind a Ward of
Relevance, so only a super-effective page lands, and its pattern casts the ward again;
`shield_per_minion`, `minions_strike` and `allies_fight`, Gravesend's, the Gravedigger's own:
rows in `minions` shield the foe and strike the witch, and allies she copies from `villagers`
with INSERT send them home; `decree_buff`, the Scriptorium's: every row of `decrees` that
disagrees with `archive` makes the foe stronger until an UPDATE corrects it; `clutter_shield`,
`clutter_power` and `keepsake_penalty`, Hoardmoor's: every row of `clutter` hides the foe until
a DELETE clears it, and deleting a keepsake hurts; `fortress_shield` and `fortress_view`, the
Drafting Halls': every row the named view shows shields the foe, so a better view of her own,
or a UNIQUE index that makes its rebuild fail, opens the way; `time_lock`, `paradox_damage`
and `paradox_mp`, the Clocktower's: while `clock` disagrees with the encounter's `truth` (created
as `almanac`, or `hearth_backup` when she has one) spells do nothing, and the cast that sets the
whole clock right strikes the foe; `trial`, `corrections_to_win`, `by_hand_to_win` and
`doubt_drift`, the Foundry's and the Null Sea's: the foe cannot be hurt, and the encounter's
`tasks` (requests, as in `data/guardians/automaton.json`) are won by catching a slip in a draft
or by answering by hand); `tables` are its own small tables
(the Archives' ledgers, the Barracks' muster, the Crypt's `lich_rule`, Gravesend's
`minions`, `villagers` and `allies`, the Scriptorium's `decrees`, `archive` and
`scribe_notes`, Hoardmoor's `clutter` and `heap`, the Drafting Halls' `bricks` and `quarry`;
`views` are its own views, name -> SELECT, the same way, and `truth` and `tasks` are the
Clocktower's almanac and the trials' requests; a foe's `pattern` may write to them too), created for that fight; `reward` is paid on a win. Text:
`encounter.<id>.name`, `.intro` and `.fled`. Each visit has its own seed.

## The concept map (`data/concepts.json`)

Every concept lists the region and guardian that teach it, two minor encounters, a puzzle that
combines it with the previous concept, a later guardian whose fight it helps, and a real-world
counterpart (`codex.counterpart.<id>`). A concept marked `built` must have all of them in the
data; `partial` or `planned` ones may name `planned:<id>` until they exist. Run
`python tools/check_concepts.py`: it fails (and so does the test suite) when a concept lacks a
recurrence, a reference is missing, or an encounter exercises a concept not yet taught.

## Trickster goals

The notice board lists the trickster goals of `data/tricks.json` as `???` until the player
finds them in a fight; then it shows the guardian's line.
