# Guardians from data

Every guardian after Sir Wherewell (the rest of Act 1, Acts 2 and 3) is defined in
`data/guardians/<key>.json` (prompt 09), with its brain and SQL style in `ai/<key>.py`. A guardian
file holds:

- `foe_id`: its row in `data/foes.csv` (HP, MP, element, weakness) and spells in `data/foe_spells.csv`;
- `level`: the protagonist's level in the fight (`data/levels.csv`);
- `concept`, `signature`, `runes`: what it teaches and writes;
- `script`: where its arrival scene is (`data/story/<script>.script`, node `<key>_intro`);
- `tables`: its fight's own tables, created next to the usual ones;
- `rules`: its fight's own rules, read by `magic/battle.py`;
- `weakness_locked`: whether a hex on its weakness is refused.

Its hint lines are nodes `<key>_<topic>` in `data/story/hints.script`; its reactions are in
`data/reactions.json`, its tricks in `data/tricks.json`, its concept in `data/concepts.json`.
These guardians are playable with `python main.py --start <key>` and in the simulator, and all of
them are on the story's road: their regions are built (`data/regions.json`) and their keys are
in `ORDER` (`ai/roster.py`, map order). After a victory the next fight is the first unbeaten
guardian of the same branch group (Act 2's four towns, picked in any order), else the next in
`ORDER`; the map still decides where the party walks. Their arrival, victory and defeat lines are
nodes `<key>_intro`, `<key>_victory` and `<key>_defeat` in their act's script
(`data/story/act1.script`, ...); `null_after` is the ending (home or stay).

## The lesson duels: the Asterisk Slime and Sir Wherewell

The first two fights teach one decision per turn and are won by practising the lesson
announced (audit, Dec 2026: repeating `LIMIT n` won 0 of 100 Slime fights). Their numbers live
in `data/duels.json` and `data/foes.csv`:

- **The Slime (250 HP).** `page_cycle: [2, 4, 1]` makes Ada's page hold 2 rows on her first turn,
  4 on the second, 1 on the third, and round again (never above what Fatigue allows). The panel
  says `PAGE: n ROWS` and the Grimoire says it at the start of each turn. `fit_shield: 0.5`: the
  Slime takes half damage unless the page is filled exactly, as many rows as it holds. Asking
  for what fits each turn wins about 9 fights in 10; any one fixed `LIMIT` loses.
- **Sir Wherewell (480 HP).** His Ward of Relevance lets only a super-effective hit land, so a
  `WHERE element = 'Storm'` is needed; a `LIMIT` that fits the purse (two Storm attacks) wins,
  the whole Storm list runs dry and loses.
- **The tactical rematch** (R at the Hearth's map table). A guardian already beaten
  (`state.beaten`) is fought with
  `tactical=True`: its pressure move comes back (the Slime's avalanche, the knight's Aegis,
  `tactical_only` in `data/pressure.json`), `tactical_hp` restores the knight's 590 HP, and the
  advice speaks every technique. The competent bot wins 60–75% of rematches.

After each cast a **result card** (`magic/explain.py`) answers four questions in plain words:
how many rows the query found and the page holds, what hit and for how much, what the foe
blocked or resisted and why, and where to look next (the weakness column). It stays until the
query is edited; while the player edits, a **forecast** line shows the rows, page, MP and the
damage the type chart promises, without casting.

## Variety: no fight is a long repetition (`data/variety.json`)

From the Sorting Sage to the Chronomancer, four rules keep a fight about ideas. The audit saw
56 of 71 queries against the twins be the same JOIN; the first fix could be dodged by adding a
column, so these rules look at what a page *casts*, never at how it is written.

- **It reads your page.** When her last two pages that struck it (`repeat_after`) cast exactly
  the same spells, a third one hits for 60% (`share`) and the Grimoire says so. One more column
  or a heal in between does not make a page new; other spells do.
- **It changes the question.** After two right answers to the same question the guardian must
  ask another: the twins renumber their code, the Lich rewrites its rule (`stale` in the
  brains), and the Sage gets bored by itself.
- **An idea understood hits harder.** From the second right answer on, each one adds 30%
  (`idea.step`) to her hits, up to 2.5 times (`idea.max`). `solves` lists what counts as a
  right answer for each guardian. A page it had read already earns nothing.
- **It loses patience.** After eight rounds (`patience.rounds`) its spells hit 8% harder each
  round, so nobody can heal for ever.

The advice (F5) leaves out a spell or takes one fewer when a page has been read
(`magic/advisor.vary`), and the simulator's bots do the same. With these rules a competent bot's
fights last 7 to 12 rounds (the twins took 42) and win rates stay in 60-75%. The lesson duels,
the trials (Automaton, NULL) and the tutorial are left out.

## The Sorting Sage (ORDER BY)

The Sage sorts everything by whatever pleases it that day, and its whim is the ORDER BY of its
own last query: the player reads it in the foe's book. A page that reaches it sorted its way
(the same first column and the same direction, read from the query by `magic/shelves.py`) hits
fully; any other page hits for `disorder_shield` of its power (0.35). The narration says which
("Not ORDER BY power ASC: 35% power"). Each of its whims also picks a different spell from its
own book (power DESC its strongest, power ASC its weakest, mp_cost ASC its cheapest, name ASC
the first in the alphabet), so its own queries show what ORDER BY plus LIMIT 1 does. Its brain
is utility + softmax (`ai/sorting_sage.py`): when the witch obeys a whim, that whim loses
`BORED` utility and the Sage changes its mind, so she must keep reading. Balance (sim):
competent about 71%, attack-only 0%, expert 97%. Trick: a catalogue, any `CREATE INDEX` on
`spells`, answers every whim and lifts the shield for good (`catalogue`). Knobs:
`disorder_shield` and the starting `whim` in `data/guardians/sorting_sage.json`, its HP and
spells in the CSVs, `TEMPERATURE` and `BORED`.

The same rule makes two minor encounters on the road out of the Library
(`data/encounters/library.json`): the Hiding Moth hides from a page in no order at all
(`whim: any`, shield 0), the Shelf Imp only respects `ORDER BY name` (shield 0.15).

## The Twin Archivists (JOIN)

One guardian in two halves. Una keeps `una_ledger` (a code for each element), Ivo keeps
`ivo_ledger` (today's open code, among codes with no partner in Una's ledger). Only the element
the two ledgers agree on, `una_ledger JOIN ivo_ledger ON code`, passes their ward; any other
spell hits for `twin_ward` of its power (0.3). The narration says which ("Not Nature: the twins
ward it (30%)"). On their turn they may renumber today's code (`UPDATE ivo_ledger`, an effect
in `data/writes.json`), so a witch who found the element by hand must look again; a page that
joins her spells to both ledgers itself follows any renumbering. Every other move of theirs is
a JOIN of their book with `twin_moves` on the spell's name. Their brain is expectimax
(`ai/twin_archivists.py`): a max node over their moves and a chance node over her reply (she
finds the open element with probability `FIND`: likely after a joined page, unlikely just after
a renumbering, unless her page joins the ledgers itself). Balance (sim): competent about 72%,
attack-only 0%, expert 97%. Trick: empty or drop `twin_moves`, and no move of theirs finds its
partner (`no_partner`). Knobs: `twin_ward` and the ledgers in
`data/guardians/twin_archivists.json`, their HP and spells in the CSVs, `FIND` and `HER_PAGE`.

Two minor encounters on the road out of the Archives (`data/encounters/archives.json`) carry
their own small ledgers (`tables`): the Paired Wisps only feel the joined element (shield 0),
the Lost Twin's ledger is mostly codes with no partner (shield 0.15). Juno Vale joins the
Hearth after the twins (`data/hearth/hearth.json`), and Sam's fourth letter arrives.

## Count Aggregor (GROUP BY / HAVING)

He counts forever and never says the total. His soldiers are rows of `muster`, one per soldier,
by company. A company with at least `quorum` soldiers (3) raises a banner; each banner shields
him (spells do `1 / (1 + banner_shield x banners)` of their damage), and his roll call is a
`GROUP BY company HAVING COUNT(*) >= 3` joined to `company_spells`, so every banner casts its
company's spell at the witch. She counts the same way and sends soldiers home
(`DELETE FROM muster`, the `desert` effect in `data/writes.json`, 2 MP a row): a company at
exactly quorum falls after one deserter, a bigger one after more, so reading the counts tells her
which banners are cheapest. He recruits from `reserves` to raise a banner again (to a company one
short of quorum) or to cushion one (to a company at exactly quorum). The narration says when a
banner falls or rises. His brain is a behaviour tree (`ai/count_aggregor.py`): mend when low,
recruit while few banners stand, call the roll while one does, Final Tally, or count again.
Balance (sim): competent about 70%, attack-only 0%, expert 95%. Trick: a trigger on `muster`
that sends every recruit home (`sent_home`). Knobs: `banner_shield`, `quorum`, the muster and
the reserves in `data/guardians/count_aggregor.json`, his HP and spells in the CSVs,
`WANT_BANNERS` in the brain.

Two minor encounters on the road out of the Barracks (`data/encounters/barracks.json`) carry
their own small muster: the Bone Swarm's piles all stand at exactly three, the Muster Ghost has a
company of four (two deserters). Sam's fifth letter arrives after the Count.

## The Nested Lich (subqueries)

The Crypt's welfare rule is nested ("help those poorer than the average of those helped last
year") and the Lich feeds on it. Its rule is one row of `lich_rule`: a `measure` (`power` or
`mp_cost`), `compare` (`below` or `above`) and an `element`. Only the spells whose measure is
below (or above) the average measure of that element's spells reach it at full power; any other
spell hits for `lich_ward` of its power (25%). That is a value inside a value, so the witch reads
`lich_rule` and puts the rule inside her WHERE: `WHERE mp_cost < (SELECT AVG(mp_cost) FROM spells
WHERE element = 'Fire')`. The narration says whether each page kept or broke the rule. When she
keeps it, the Lich rewrites it (`UPDATE lich_rule`, the `rewrite` effect in `data/writes.json`)
to the rule that would have let through the fewest of the spells she just cast, so she must read
it again. Its own queries pick a spell by a value inside a value (power above, or below, the
average of its book). Its brain is Monte Carlo tree search with UCB1 (`ai/nested_lich.py`) over
a small model of the fight (its HP and MP, her HP, how likely her next page keeps the rule); the
new rule itself is decided, not searched. The Grimoire's advice carries the rule as a subquery.
Balance (sim): competent about 72%, attack-only 0%, expert 100%. Trick: empty or drop its rule
(`unwritten`): no rule, no ward. Knobs: `lich_ward` and the first rule in
`data/guardians/nested_lich.json`, its HP and spells in the CSVs, `ITERATIONS`, `HORIZON`, `KEEP`
and `SCALE` in the brain.

Two minor encounters on the road out of the Crypt (`data/encounters/crypt.json`) carry their own
fixed rule: the Nesting Doll's (power below the average Storm spell) and the Echo Bat's (cheaper
than the average Light spell). Sam's sixth letter arrives after the Lich.

**The end of Act 1.** A scene that follows a guardian's victory, before the Hearth, is a node
`<guardian>_after` in its script: `nested_lich_after` jumps to `act1_end`, where the Grimoire
reads back the player's own first query (from the Codex) and their best one (the cast that used
the most techniques, from the cast log, `save/stats.py` `best_cast`). A line writes them as
`{first_query}` and `{best_query}`.

## The Gravedigger (INSERT)

He raises the dead: every raise is `INSERT INTO minions ... SELECT ... FROM graves`. Each minion
shields him (`shield_per_minion`: spells do `1 / (1 + that x minions)` of their damage) and hits
the witch at the end of every round (`minions_strike`). The answer is the same verb:
`INSERT INTO allies ... SELECT ... FROM villagers` brings real people to her side, and each ally
banishes a minion at the end of the round, then strikes him once none are left
(`allies_fight`). His brain is a behaviour tree (`ai/bt.py`, `ai/gravedigger.py`): mend when
low, raise while there is room, punish a witch with allies, dig otherwise. Balance (sim): the
competent bot wins about 73% of first attempts, the attack-only bot 13%. Tricks: a trigger on
`minions` that lays every risen back down (`grave_trigger`). Knobs: the graves' `power`, his HP
in `data/foes.csv`, `RAISE_ROWS` and `MAX_MINIONS` in `ai/gravedigger.py`.

## The Cursed Scribe (UPDATE)

Stone `decrees` state wrong facts, and each wrong one (it differs from the `archive`) makes him
stronger: his spells hit `1 + decree_buff x wrong` harder and the witch's hit that much softer.
She reads the archive and corrects the stone with UPDATE; one UPDATE with a subquery fixes as
many rows as her page holds. On his turn he may copy a forgery back from `scribe_notes`. His
weakness is carved in stone (`weakness_locked`): a hex is refused. His brain is utility +
softmax (`ai/scribe.py`): rewrite grows more useful the more decrees are true, Decree of Pain
the more are wrong. Balance (sim): competent about 72%, attack-only 0%. Trick: burn his notes
(`DELETE FROM scribe_notes`) and he can no longer remember his lies (`burn_notes`). Knobs:
`decree_buff`, his HP and spells in the CSVs, `TEMPERATURE` and the utilities.

## The Hoarder (DELETE)

He fills `clutter` from his `heap` (an `INSERT ... SELECT` of his own); every row absorbs spells
(`clutter_shield`) and makes his own spells heavier (`clutter_power`). The witch clears the room
with DELETE, precisely: rows with `keepsake = 1` are people's treasures, and deleting one costs
`keepsake_penalty` HP and a line she will remember. A DELETE without a WHERE is announced as a
tragedy (the Rule of the Page still saves most of the room). His brain is a state machine
(hoarding, guarding, lashing, sulking) with a planner for *what* to hoard (`ai/hoarder.py`): if
she deletes precisely, he hides keepsakes among the junk; if she is careless, he piles bulk.
Balance (sim): competent about 70%, attack-only 0%. Trick: empty his heap and he has nothing
left to keep (`empty_heap`).

## The Chronomancer (transactions and backups)

He rewrites the town's history in `clock` every turn, in one transaction block (his book
teaches BEGIN ... COMMIT), and any copy of the clock the witch makes during the fight (he
watches). While any hour lies he is out of time's reach (`time_lock`: spells do nothing). The
truth survives only in a state he never saw: the witch's world backup from the Hearth (the fight
adds it as `hearth_backup`; without one, Esme's `almanac`). When her cast leaves the clock
exactly as the backup says, the paradox strikes him (`paradox_damage` of his HP, for
`paradox_mp` MP). His brain is Monte Carlo tree search over snapshots of a small model of the
fight (`ai/chronomancer.py`). Balance (sim): competent about 72%, attack-only 0%. Trick: a
trigger on `clock` freezes time (`frozen_clock`).

## The Architect (views and constraints)

His fortress is a VIEW over `bricks`, and every row it shows shields him
(`fortress_shield`). Each build is one transaction: INSERT two stones of the same name from his
`quarry`, DROP the view, CREATE it again (his book teaches CREATE VIEW). The witch wins with a
constraint he trips on, a UNIQUE index on `bricks(name)` (first she deletes the copies; then his
paired INSERT fails, the whole transaction fails, nothing is rebuilt), and a better view of her
own, which then stands. His brain is expectimax (`ai/architect.py`): his move, then a chance
node for her reply. Balance (sim): competent about 70-75%, attack-only 0%. Trick: move his quarry
(`ALTER TABLE quarry RENAME ...`) and he has nothing to build with (`no_quarry`).

## Balance evidence

`python -m sim.metrics` prints, for every guardian, the competent and attack-only win rates,
the mean battle length, the entropy of its actions and the mutual information between the
witch's last technique and its next action (the school build's metrics).

`python -m pytest --runslow` runs each Act 2 guardian's band over 200 simulated first attempts
(the competent bot must win 60-75%, the attack-only bot must lose); the default run checks the
same over 40 fights.
