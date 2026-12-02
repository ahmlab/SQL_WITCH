# Writes as spells

From Act 2 the protagonist changes the world (prompt 09 §1). A write has effects by **what it
changed**, never by names in a result. Code: `magic/writes.py` (the contract) and
`magic/cast.py` (where it runs); data: `data/writes.json`.

## Effects

Each entry of `data/writes.json` names a table, the verb that counts, the effect and its MP per
row:

| effect | what triggers it | what it does |
|---|---|---|
| summon | a row inserted into `allies` | an ally joins the fight; it must copy a real row of `source` (`villagers`) on the `match` columns, and the same person cannot come twice |
| banish | a row deleted from `minions` | a foe's summon is gone |
| hex | `enemies.weakness` updated | the foe becomes weak to that element (super effective); a guardian with `weakness_locked` refuses it |
| correct | a row of `decrees` updated | a wrong decree is put right (the Cursed Scribe) |
| clear | a row of `clutter` deleted | clutter is cleared (the Hoarder) |

## The Rule of the Page still applies

Every changed row is paid (`mp` x rows) and echoed on the page (`+` inserted, `~` updated, `-`
deleted), but only the first rows that fit on the page take effect; the rest are paid and
**undone**, like overflowed spells. A change the caster cannot pay for is undone too, so the
database keeps only the changes that took effect. A transaction block (`BEGIN; ...; COMMIT;`) is
one cast: one cost, one snapshot, one Rewind step. A write that touches no effect table works as
before: an action that ends the turn, with the world's reactions.
