# Art bible

How SQL Witch looks, and the rules that keep it looking like one game (prompt 10 §2, pillar 6,
decision D8: visual design is made with generative AI by the team, then forced into this look).

## Resolution and scaling (D9)

- The world is **laid out on a 320x180 grid** (one logical pixel) and **drawn at 1280x720**: four
  real pixels per logical pixel. Positions, sizes and budgets below are in logical pixels.
- Art is painted at HD (4x) and placed on the grid: a sprite's edges sit on real pixels, and the
  window scales the 1280x720 frame by a whole number when it can (`engine/render.py`).
- Generated images are made 4-8x larger than they will be shown and **conformed** down
  (`tools/art/conform.py`): area filtering, the palette, hard alpha.

## Palette

- **32 colours** (`engine/render.py`, `PALETTE`), from INK to BRICK. Every colour on screen is one
  of them, or a mix between two of them in HD shading.
- **Per region, three accent colours, never more** (`accents` in `data/scenery/<region>.json`).
  The conform step allows the palette plus those three; anything else is rejected.
- **Light is a ramp, not a filter**: dawn, day, dusk and night map every palette colour onto
  another palette colour (`data/scenery/palette_ramps.json`). Art is painted at night; the ramp
  makes the other times.

## Characters

- Characters stay **pixel sprites made with pixel tools** and the layer system of prompt 6
  (`docs/ART_PIPELINE.md`); generated images are only references for them.
- Proportions: the protagonist is 20x41 logical pixels (80x164 HD), a head about a fifth of the
  height; guardians range from 40 (the Slime) to 60 (the Knight) logical pixels tall.
- **Outlines**: one HD pixel of INK around a character or prop; backgrounds have none.

## What reads at 320x180 (detail budgets)

- A background has **at most four planes** (sky, far, mid, near) **plus one foreground** layer of
  silhouettes, and **at most six animated props**. `tools/import_scenery.py` enforces it.
- The battlefield (rows 0-100) must leave the guardian and the protagonist readable: no prop with
  more contrast than a character; the Grimoire (rows 100-180) is never covered.
- Text is never painted into art: every word on screen is the i18n layer (pillar 7).

## UI chrome

Cream panels with an INK border, VIOLET titles, GOLD for what glows (runes, Focus), WINE for
errors. The Grimoire is leather and cream; its right page is the one place rows appear.

## VFX vocabulary (the cast sequence)

Incantation (keywords light in order) -> ink (rows write themselves) -> release (castable rows fly
as projectiles of their element) -> overflow (unread rows drip as grey ink) -> impact (flash,
number, shake; a crit stops time for a beat). Element colours: `ELEMENT_COLOURS`. Every effect
respects reduced motion and the flash toggle.

## References, in words (no copying)

- The sky is a table: faint column rules and a header row of column names over a night sky, a star
  in some cells like values.
- Medieval manuscript margins: inked borders, gold leaf, small animals in corners.
- Lantern-lit studies; candle glow is warm, additive, never white.
- Picture books of quiet villages at night: lit windows, smoke, long hills.
- Grey-on-grey for the Null Sea, colour seeping back as the player wins.
