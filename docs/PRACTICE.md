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
| `goal` | `value` (one row, one value), `set` (the reference's rows, in any order), `sequence` with `key` (the same rows, ordered by `key` as the reference is: the Library's ORDER BY puzzles), `contains` with `key` and `costs` (query golf: the result must hold them), `after` with `check` (a write puzzle, below) |
| `goal.names` | column names the task asks for (`["came_home"]`): the answer must use them (`AS came_home`). Otherwise names are free: `name AS merchant` is as good as `name` |
| `goal.match` | `"key"`: only the `key` column counts, whatever other columns the answer shows ("show me the four orders") |
| `goal.requires` | techniques the task asks for by name (`["JOIN"]`); say so in the prompt |
| `goal.objects`, `goal.then` | write puzzles: the kind of object the answer must create (`{"approved_rooms": "view"}`), and SQL the puzzle runs afterwards to see that the world still reads right (a view follows its table, a copy does not) |
| `variants` | other copies of the data, each a list of SQL patches (`[["UPDATE households SET income = 74 WHERE name = 'Brand'"]]`): the answer must be right on every copy, so a typed number or a lucky `LIMIT 1` is not |
| `goal.type` `some` | any `goal.count` rows of the reference's result: use it when the request sets no order ("any two fields"), so no lucky pair is demanded |
| `goal.repeat` | write puzzles: the answer runs that many times, so an INSERT that adds the same names again is wrong |
| `before` | a warm-up: open before the region's guardian |
| `prior` | the warm-up prepares the concept without using it (ids before JOIN, a SELECT before a DELETE): attempts are recorded, no level is earned |
| `path` | on the suggested path though it is neither a warm-up nor a proof (the farm) |
| `predict` | SQL giving one whole number, asked before she writes (`practice.<id>.predict`). The tables are shown whole beside the question, so keep them at 8 rows or fewer. A wrong guess costs nothing |
| `proof`, `why` | the guardian's proof (below) and the right answer, 1 to 3, of the question asked after solving it (`practice.<id>.why.ask`, `.why.1` to `.why.3`) |
| `template` | cloze only: the carved query with one `____`; the player writes only the blank |
| `draft` | what the editor starts with |
| `speaker`, `hints`, `reveal_after`, `reward` | who asks; how many hint keys; after how many wrong answers the reference is shown; coins and items paid on the first solve |

Text lives in `data/i18n/en.json`: `practice.<id>.title`, `.prompt`, `.hint.1`, `.hint.2`,
`.done`.

**How an answer is judged** (the audit of December 2026 found answers passing by accident): the
whole shape counts, the same number of rows and columns and every row of the reference,
duplicates included; values decide which of the answer's columns is which, so column order and
aliases are free unless `goal.names` asks for a name. The answer runs on the puzzle's tables and
on each of its `variants`; a query that reads no table when the reference does ("SELECT 35") is
refused. A wrong answer shows the **first concrete difference** (`practice.diff.*`: a row too
many, a missing column, the wrong order, right only by chance on this copy), then the next hint.
A test checks that no untouched `draft` solves its own puzzle.

**Two actions at the desk.** F5 **tries** a query on a fresh copy: the result is shown, nothing
is judged, no Fatigue, no reward, so testing an idea (the average first) is free. CTRL+ENTER
**hands it in**: a wrong answer costs `rise.wrong_answer` Fatigue (`data/fatigue.json`) and
shows the difference and the next hint. After `reveal_after` wrong answers the reference is
shown and, if the puzzle has `variants`, the desk moves to another copy of the data and clears
the editor: the player writes the idea again on other data. A success after the reveal is
recorded apart (`story.assisted`). The prompt stays on top; feedback has its own strip (F4 swaps
it with the table list), F3 shows prompt, carved query and feedback at full size, and PAGE
UP/DOWN walk a long result (SHIFT for a wide one).

**Query golf** scores the rows returned and the MP they would cost (every row naming a spell of
the `costs` table pays its `mp_cost`); the companion's `reference` is par. Golf is done (and
pays) only at or under par: a heavier bag keeps its score and says so. The companion's query is
shown afterwards and recorded in the Codex. It never measures time or keystrokes.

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

The Foundry's proof has two: the orders exactly on the limit, and nobody named for a tie.

**The proofs.** Every guardian has one puzzle with `"proof": true`: other tables, a number to
predict, the query on a blank page (or a draft to change), then one question about why it works.
It opens when the guardian is beaten, and it is the only way to the learning medal: solved alone
(no hint, no answer shown that day) and the why right at the first go. Winning the fight does
not count, because a fight can be won another way. A proof can be done again at any time; each
go opens on the next copy of the data (`variants`, at least one). `tests/test_proofs.py` holds,
for each proof, the usual mistake it must catch: add yours to `WRONG` when you change one.

**What comes next.** The board opens on `practice.suggested`: the farm, then the proofs of the
guardians beaten, then the warm-ups of those ahead, in story order; the Hearth names it in its
message box. The warm-ups build up: quotes and one filter before WHERE; ids and repeated senders
before JOIN; COUNT, SUM and AVG over one table before GROUP BY; a SELECT of the rows a write
would touch, and `BEGIN ... ROLLBACK`, before writes. Everything else on the board is optional.

**Quests** are the Hearth's notice board: three per region, with rewards.

**When puzzles open** (`magic/practice.board`): every region she can walk to now
(`magic/worldmap.unlocked`: the order is fixed in Act 1, her choice in Act 2, and the Clocktower
waits for the four towns) opens its warm-ups, the puzzles with `"before": true`, marked
"(warm-up: LIMIT)". A warm-up introduces its region's own idea, so it is never marked as needing
it. The rest of a region opens once its guardian is
beaten. A puzzle whose `concept` comes later in `data/concepts.json` stays on the board,
optional, marked "(needs WHERE)". The board lists regions in story order, scrolls with the
choice (UP/DOWN, PAGE UP/DOWN), says where it is, and shows the chosen entry's region, concept
and state: new, solved, or solved with help.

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
