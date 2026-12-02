# Art pipeline: layered characters

The protagonist is built from layers the player chooses in the character creator: body, outfit,
hair, hat and accessory (`data/characters/witch.json` lists the options). Each option is one
sprite sheet; the game stacks them, recolours them and animates them.

## Folders

```
assets/characters/witch/<layer>/<option>.png + .json            the sprite, seen from behind
assets/characters/witch/portrait/<layer>/<option>.png + .json   the dialogue portrait
```

Export from Aseprite with `--format json-array --list-tags`: frames one after another, each with
its duration, and one tag per animation. Every option of every layer must have **every tag**
with the **same number of frames** and the **same frame size** (80 x 164 for the sprite, the
20 x 41 logical grid at HD, and 128 x 128 for the portrait):

| Tag | Frames | Notes |
|---|---|---|
| `idle` | 4 | loops |
| `cast` | 6 | frame 4 fires the projectile (an event in `witch.json`) |
| `hit` | 3 | interrupts anything but `faint` |
| `faint` | 5 | terminal: holds its last frame |
| `victory`, `rest` | 4, 2 | loop |
| `walk_left`, `walk_right`, `walk_up`, `walk_down` | 4 each | loop |

A portrait sheet has one frame per emotion, each a tag: `neutral`, `happy`, `sad`, `angry`,
`surprised`.

## Colours

Paint only with the game's 32 palette colours (`engine/render.py`) and these **swap colours**,
which the game replaces with the player's choices when it loads the sheet (light and dark):

| Part | Light | Dark |
|---|---|---|
| skin | 255, 0, 255 | 190, 0, 190 |
| hair | 0, 255, 255 | 0, 180, 180 |
| outfit (primary) | 255, 255, 0 | 180, 180, 0 |
| trim (secondary) | 0, 255, 0 | 0, 170, 0 |

The creator offers named pairs of palette colours for each part (`colours` in `witch.json`), so
any combination stays inside the palette. The game also draws a one-pixel ink outline and a
small shadow; do not paint them.

## Checking and importing

```bash
python -m tools.import_sprites validate
```

It checks every sheet and every portrait: all tags, frame counts, frame sizes, and that every
pixel is a palette or swap colour. To bring in an artist's export (a folder laid out like
`assets/characters/witch/`), check and copy it in one step:

```bash
python -m tools.import_sprites import path/to/export
```

Until the art arrives, `python -m tools.import_sprites placeholders` draws simple programmatic
layers for every option, so the creator, the battle and the portraits all work. The default look
(Ada) keeps the artist's hand-made battle sprite (`assets/sprites/ada_back.png`).

## HD (1280x720)

The game draws on an HD canvas, four real pixels per logical pixel, laid out in the 320x180 grid
(decision D9, revised). The guardians, backdrops, the Grimoire, Ada and the title are painted by
code at full resolution in `engine/hd_art.py` (gradients and soft edges between palette colours),
and placed with `gfx.blit_hd` at logical positions. An artist's HD sprite replaces a piece by
being loaded there instead: paint it at 4x its logical size (Ada: 80 x 164 pixels for her 20 x 41
grid) and keep its feet where the old sprite's were. The layered creator sheets are HD too (80 x 164,
hd_scale 4 in `witch.json`): paint them with hard pixels (no anti-aliasing), so every pixel is a
palette or swap colour and the creator's colours replace the swap colours exactly.

## Scenery (layered backgrounds, prompt 10)

A region's background is a data file, `data/scenery/<region>.json`: its layers back to front
(a procedural `generator` placeholder from `engine/layers.py`, or an `image` in
`assets/scenery/`), each with a `parallax` factor, an optional `scroll` (clouds) and `sway`
(foreground), its animated `props` (with an optional additive `light`), its `weather` (rain, snow,
ash, leaves, embers, fireflies) and its `framings`: how the battle, dialogue, title, result and
Hearth views place the same scenery. Time of day comes from `data/scenery/palette_ramps.json`
(regenerate with `python tools/art/make_ramps.py`, then edit by hand if needed). Reduced motion
(screen shake off) turns off particles, sway and scrolling.

To replace a placeholder with generated art: generate the plane (`docs/ART_PROMPTS.md`), conform
it, check it, then point the layer at it:

    python tools/art/conform.py raw/glade_far.png assets/scenery/glade/far.png --size 1472 720 --accents FOREST TEAL BUTTER
    python tools/art/side_by_side.py raw/glade_far.png assets/scenery/glade/far.png review.png
    python tools/art/consistency.py assets/art/anchors assets/scenery/glade/far.png
    python tools/import_scenery.py glade

and in the region file: `{"id": "far", "kind": "image", "path": "glade/far.png", "parallax": 0.15}`.

## The generative pipeline

- **Placeholders and masks:** `python tools/art/export_placeholders.py` writes every region's
  procedural planes as PNG at the generation size (4x, plus the parallax margin) with sidecars.
- **Conform** (`tools/art/conform.py`): area downscale, nearest palette colour (32 + the region's
  three accents), hard alpha, optional INK outline; `check()` rejects stray colours and
  anti-aliased fringes.
- **Consistency** (`tools/art/consistency.py`): palette histogram and edge density against the
  style anchors; outliers are flagged for regeneration.
- **Sidecars** (`tools/art/sidecar.py`): every generated file has a JSON next to it with its
  prompt, seed, model and template; the test suite fails on any PNG under `assets/scenery/`
  without one.
- **Portraits:** `python tools/art/contact_sheet.py sheet.png` shows every option in every
  emotion.
