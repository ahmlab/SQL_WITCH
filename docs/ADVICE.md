# The Grimoire's advice

What suits the witch right now, said plainly, with the exact query to cast. `magic/advisor.py`
reads the battle; `data/advice.json` holds the rules; the texts are `advice.*` keys in
`data/i18n/en.json`. The advisor never casts anything (pillar 3: the Grimoire is never
bypassed): it writes the query into the editor, and the player reads it and casts it.

## On screen

F5 (rebindable: Settings, `bind.advice`) opens the advice page during the player's turn: the
reason in one paragraph, the query in a box, and how the query works, clause by clause. F5 again
or TAB writes the query into the editor, laid out on lines like the guide's examples. ESC or any
other key closes the page. Outside the player's turn the Grimoire says "not now".

The Hint Director uses the same advice as the last rung of most hint ladders (`"@advice"` at the
end of a topic's `steps` in `data/hints.json`): after the guardian's taunt and the Grimoire's
nudges, the Grimoire says the advice aloud. On an empty page it also writes the query there; over
a half-written query it never overwrites, it says "press F5" instead. Each topic says its advice
once per fight.

## The rules (`data/advice.json`)

Rules are tried top to bottom; the first whose `when` holds is the advice. A rule has:

| Field | Meaning |
|---|---|
| `id` | A short name. Telemetry records it (with consent) when advice is opened and when it is taken. |
| `when` | A condition in the dialogue-script language (`docs/WRITING.md`) over the facts below. |
| `say` | The i18n key of the reason. The facts fill its `{placeholders}`. |
| `why` | Optional: the key explaining the query. `a+b` joins two keys. |
| `sql` | The query, with `{fact}` placeholders. Text facts are quoted for SQL by the advisor, so write `name = {heal_item}` without quotes of your own; an item called `Ada's Tea` stays safe. `{fact!raw}` inserts a name as it is (a table or view name). |
| `key` | Instead of `sql`: the key binding to press (`rewind`, `automaton`). Its key name fills `{button}`. |

Every query is checked by the guard before it is offered, so a rule cannot offer a forbidden
query; a rule whose `sql` needs a fact the battle does not have is skipped.

The order matters, and it is the advice's judgement:

1. The world is broken: rewind (nothing else works on a broken floor).
2. The foe's Aegis: the cleansing item. A telegraphed big spell: a ward first.
3. A volley that surely finishes the foe: cast it, even at low HP.
4. Low HP (under 35%): the strongest heal she can pay for, or the healing item.
5. Not enough MP for any attack: the Ether.
6. The enemy not yet read: a free look at `enemies`.
7. The guardian's mechanic, when it is worth fixing: summon allies, correct the decrees, clear the
   clutter, restore the clock, lock the fortress with a rule and hide it behind a view, ask the
   Automaton for a draft. The same rules serve the minor encounters that share a guardian's
   tables (they read the fight's rules, not its name); the UNIQUE rule is suggested only
   against a foe that rebuilds from a `quarry`, so a wall that never rebuilds gets the better
   view straight away (`rebuilds`, `fortress_open`).
8. The next hit could knock her down (`hp_points <= danger`): heal, if the heal leaves her
   above that hit (`heal_saves`); a heal that only delays the fall is a wasted turn.
9. The foe is out of reach (an Aegis, a full shield of minions): a look, and wait.
10. The attack the advisor found (below), and the last rule, which always holds. When the
    guardian has read a page (`data/variety.json`), the attack leaves out one spell or takes one
    fewer, whichever hits harder.

Mechanics come before the danger heal on purpose: against the Scribe, healing while the decrees
stay wrong loses; fixing them takes the strength out of its hits. The simulation showed it
(0.1 wins with the heal first, 0.95 with the decrees first).

## The facts

What the advisor reads, by the names the rules use. Only what the player could see.

| Fact | Meaning |
|---|---|
| `turn`, `hp`, `hp_pct`, `hp_points`, `mp`, `max_mp`, `ward`, `rows` | The witch: HP as a ratio, a percentage and points; `rows` is how many rows her page reads (Fatigue, Focus). |
| `foe`, `foe_hp`, `foe_element`, `aegis`, `shield` | The foe; `shield` is the minions' damage multiplier (0 = out of reach). |
| `danger` | The hardest hit the foe landed in its last three turns, divided by the lowest damage roll (0.85): what the next hit can be. |
| `integrity` | `intact`, `altered`, `damaged`, `broken` (`docs/FREEDOM.md`). |
| `seen_enemies`, `looks_left` | Has she looked at `enemies` yet; free looks left this turn. |
| `telegraphed` | The foe's last query was its telegraph (the big turn comes next). |
| `cleanse_item`, `ward_item`, `heal_item`, `ether_item` | The first item of each kind left in the satchel (or nothing). |
| `heal_spell`, `ward_spell`, `cheapest_attack` | The strongest heal and ward she can pay for; the cheapest attack's cost. |
| `minions`, `allies`, `allies_fight`, `villagers_left`, `summon_rows` | Act 2 summons. |
| `wrong`, `fix_rows`, `junk`, `clear_rows`, `fortress`, `locked`, `fortress_view`, `truth_table` | The mechanics: wrong decrees or clock rows, clutter, bricks. `fix_rows` and `clear_rows` are how many rows one write can fix and pay for. |
| `scribe`, `hoarder`, `chronomancer`, `architect`, `trial` | Which mechanic this fight has. |
| `attack_sql`, `spells`, `count`, `cost`, `damage`, `sure`, `finishes` | The attack found (below): what it casts, its cost, its expected damage, the least it can do, and whether that is enough to win. |
| `element`, `weak_list`, `resisted`, `super_effective`, `cap` | The elements it uses, the foe's weaknesses and resistances, the price cap in its WHERE. |

To add a fact, add it to `facts()` in `magic/advisor.py` and to this table.

## How the attack is found

The advisor does not guess: it writes candidate queries and runs each one, read-only, on the
battle's own tables. The candidates combine an element filter (one element, `IN` the elements the
foe is weak to, `NOT IN` the ones it resists, or a `JOIN` with `type_chart` that orders by
`power * multiplier`), an order (`power DESC` or `mp_cost`), a price cap (`mp_cost <= ...`) and a
`LIMIT`. A candidate counts only if every row it returns can be paid in order with her MP and fits
on her page (no fizzle, no overflow). It keeps the one with the most expected damage; the JOIN
version is offered only when it does at least 10% more than the best simple query, because it is
harder to read. Its `LIMIT` is rewritten to the number of rows the query really returns, so the
query says exactly what will happen.

Writes are sized the same way: a write pays for every row it changes but only the rows on the
page take effect, so the clutter and decree rules fall back to `..._some` versions that change
only `clear_rows` / `fix_rows` rows (a subquery with a `LIMIT`).

## Only the words she has seen (lesson duels)

In a lesson duel (`data/duels.json`, not the tactical rematch) the advice uses only the
techniques the witch came in with plus the guardian's lesson (`Battle.vocabulary`): in the
Slime's duel `SELECT name FROM spells LIMIT n` with n the page this turn, at Sir Wherewell's
`... WHERE element = 'Storm' AND kind = 'attack' LIMIT n`. A rule whose query needs other words
(ORDER BY, JOIN, an alias) is skipped there. The rematch gets the full advice.

## Changing it

- New advice: add a rule to `data/advice.json` where it belongs in the order, and its `say` (and
  `why`) key to `data/i18n/en.json` (then `tools/translate.py`, `docs/LOCALISATION.md`).
- Wording: edit the `advice.*` keys. `{fact}` placeholders are listed above.
- Tests: `tests/test_advisor.py` checks that every rule's text exists, that every offered query
  passes the guard, that the attack casts exactly what it promises, that mechanic advice fixes the
  mechanic, that following the advice wins most fights, and the F5 page.
- Balance: following the advice alone (20 seeds) wins slime 0.9, knight 0.75, scribe 0.95,
  hoarder 0.95, gravedigger 0.7, chronomancer 0.8, architect 0.8. The advice is meant to be good,
  not perfect: reading the foe's book and planning a turn ahead still beats it.
