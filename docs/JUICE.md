# Juice: every keystroke is a spell

Prompt 12. Writing a query feels like casting, without turning it into a typing game: nothing
here rewards speed. The code is `engine/juice.py` (the cast sequence and the overlays),
`engine/fx.py` (particles, bolts, projectiles), and the battle scene. Every number is in
`data/fx.json`; the sounds are in `assets/audio/sounds.json` (made by `python -m
tools.make_sounds juice`).

## What there was, and what was added

The survey before this prompt (step 0):

| Moment | Before | Added |
|---|---|---|
| A key | a pentatonic note per letter (a word climbs the scale), sparks that grow with typing speed, the page edge glows while typing | wet ink (the newest letter stays bold for `wet_ms`), ink droplets (`splash`), a smudge where backspace erased (`smudge_ms`), the quill cursor leans forward while writing and back while erasing (`tilt_ms`) |
| A keyword | its rune glows and chimes (a chord), 10 sparks | 3–5 motes in the keyword's own colour |
| A clause | nothing | a short resolve when it is whole: `FROM spells`, `LIMIT 4`, `WHERE kind = 'attack'` |
| A technique | the Codex page unlocks (narration) | the Codex badge pulses the first time a technique is used in this run (`codex_pulse_ms`) |
| A cast | a shimmer, rows inked at 40 ms, drips under an overflowing page, then the narration | the cast sequence (below) |
| A hit | an element-coloured bolt, a flash, a number, a shake on a crit | super effective: a bigger number and a two-tone chord; immune or deflected: a dull thud and a visible 0; a crit holds the picture for `hitstop_ms` |
| A write | narration lines | its own beat: an inserted row slides in, an updated one flips like a tile, a deleted one burns |
| Moments | Focus glow, Fatigue blur, Invitation sound, victory sting | the Rewind turns the page backwards with a tape sound; the Invitation rings the page; a Scroll is stamped with a seal; the defeat sting goes through the music system too (`battle_defeat_sting`); the Hearth's fire crackles now and then; a letter rustles as it opens |

## The cast sequence

When a cast ends the turn, `juice.build(report)` turns the already-resolved report into cues:

1. **Incantation**: the query's keywords light up on the page in the order they are written,
   each with a rising note (`incant_ms` apart, at most `incant_max`).
2. **Ink**: the result's rows write themselves, a soft scratch each (`ink_row_ms`).
3. **Writes** (INSERT, UPDATE, DELETE): one beat per changed row on the page (`write_row_ms`).
4. **Release**: every row that cast lifts off the page and flies to the witch's hand in its
   element's colour; her cast pose starts with the first (`release_ms` apart, `flight_ms` each).
5. **Overflow**: every unread row drips away while the MP it cost drains from the bar, one
   falling fizz each (`drip_ms`, at most `drip_max`).
6. **Impact**: the hits the narration already plays (`impact_ms` is the gap before them).

The narration waits behind a silent beat as long as the sequence. A sequence longer than
`budget_ms` (2.5 s) is compressed to fit; a 4-row cast takes about 1.5 s, a 12-row overflow
about 1.6 s. **Any key skips it**: what is left happens at once without sound or particles (the
MP bar still shows what the overflow cost), and every row is inked.

A free look (a scry that does not end the turn) has no sequence: looking stays instant.

## Rules every effect keeps

- **It never changes the fight.** The report is resolved before the sequence starts; a cue only
  shows it. Particles use the game's visual random generator (`game.vfx`), never the battle's
  (a test checks the battle rng is untouched while a sequence plays).
- **Reduced motion** (Settings: screen shake off): no particles, no projectiles, no tilt, no
  write bands, no ring, no page flip, no hit-stop. The seal appears at its final size. The sounds
  stay. **Flashes off**: no hit flash.
- **Off in tests and the simulator** (`SQL_WITCH_FX=0`, set in `tests/conftest.py`);
  `tests/test_juice.py` turns it on.

## Changing it

- Timing and counts: `data/fx.json` (all in milliseconds). Make the whole cast shorter with
  `budget_ms`; make a single phase faster with its own number.
- A sound: replace its file in `assets/audio/` or point `sounds.json` at another file. The
  generated ones are in `make_juice_sounds()` in `tools/make_sounds.py`.
- A new effect: a cue kind in `juice.build` and its case in `BattleScene._cue`, or an overlay
  kind in `juice.Overlays.draw` (add it to `MOVING` if it moves). Then a test in
  `tests/test_juice.py`: it fires once, it can be skipped, reduced motion suppresses it.
