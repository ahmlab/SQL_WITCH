# Guardians from data

Act 2 and 3 guardians are defined in `data/guardians/<key>.json` (prompt 09), with their brain
and SQL style in `ai/<key>.py`. A guardian file holds:

- `foe_id`: its row in `data/foes.csv` (HP, MP, element, weakness) and spells in `data/foe_spells.csv`;
- `level`: the protagonist's level in the fight (`data/levels.csv`);
- `concept`, `signature`, `runes`: what it teaches and writes;
- `script`: where its arrival scene is (`data/story/<script>.script`, node `<key>_intro`);
- `tables`: its fight's own tables, created next to the usual ones;
- `rules`: its fight's own rules, read by `magic/battle.py`;
- `weakness_locked`: whether a hex on its weakness is refused.

Its hint lines are nodes `<key>_<topic>` in `data/story/hints.script`; its reactions are in
`data/reactions.json`, its tricks in `data/tricks.json`, its concept in `data/concepts.json`.
These guardians are playable with `python main.py --start <key>` and in the simulator; they join
the story's road when their regions are built (`data/regions.json`).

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
