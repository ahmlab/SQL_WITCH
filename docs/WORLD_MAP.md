# The world map

Codd as nodes and roads (prompt 08 §5). Rules: `magic/worldmap.py`; screen:
`engine/worldmap.py`; data: `data/regions.json`.

## Regions

Each region in `data/regions.json` has: `guardian` (a key of `ai/roster.py`, or null for a
place with no guardian, like the Crossroads), `act`, `at` (where it sits on the map, in logical
pixels), `requires` (the regions that must be cleared first), `built` (an unbuilt region is
drawn faint and cannot be entered yet), `encounters` (the minor encounters on the road leaving
it), `signs` (signposts on the road into it: i18n keys of lore and quest hints, shown one after
another during the walk) and `palette` (two colour names of the game's palette). Names are
`map.region.<id>`.

A region is **cleared** when its guardian is beaten (the Glade once the tutorial is behind; a
place without a guardian once visited). It is **unlocked** when everything it requires is
cleared. Act 2 branches through `groups`: from the Crossroads the party picks `pick` of the
group's regions in any order, and the others open once those are cleared; the Clocktower
requires all four.

## Walking and fast travel

Leaving the Hearth opens the map on the road to the next region of the story. The walk takes a
couple of seconds, raises Fatigue by `rise.region` (`data/fatigue.json`), shows the signposts,
and may meet a minor encounter: `encounter_chance` per walk, chosen from the origin's
`encounters`, seeded by the run, the road and the visit. Arriving at a region with its guardian
still standing plays its arrival scene; a cleared region opens its Hearth. A place with no
guardian plays its own scene the first time, when its act's script has a node named after it
(`crossroads` in `data/story/act2.script`: the turn from reading to writing), then the Hearth.
Every region from the Glade to the Null Sea is built; `tests/test_story_road.py` walks the
whole road by these rules, from the Slime to NULL. From the Hearth's
**map table**, the party can fast travel (instantly, without Fatigue) to any cleared region, and
**R** fights the chosen region's guardian again: the tactical rematch (docs/GUARDIANS.md), with
its full rules, no coins or drops, nothing lost, and the story left where it was.
Each walk moves the time of day on (dawn, day, dusk, night), and the map's light follows it and
the party's Fatigue. The save keeps the region and the position (`region`, `position`).
