# Prompt 10 — Art direction: generative-AI art pipeline, background layer system, style bible

Read `docs/plan/00_MASTER_PLAN.md` pillar 6, `docs/story/02_world.md` and `docs/ART_PIPELINE.md`.
Decision D8: **all visual design is produced with generative AI**, by the team, with this pipeline.
Characters stay simple pixel sprites (generators are poor at consistent sprite sheets, so sprites
are made with pixel tools and the layer system of prompt 06, using generated images only as
references). Backgrounds, portraits and props are generated, then forced into the game's look.

---

## 0. Read and report

Read `engine/scenery.py`, `engine/render.py`, the current backdrop code (bands, stars, trees), and
the 32-colour palette. Report in 10 lines how a background is drawn today and your layer plan.

## 1. Layered backgrounds (`engine/scenery.py`)

- A background is a data file (`data/scenery/<region>.json`) listing layers back to front: image
  or procedural generator, parallax factor, scroll speed, tint, and animated props (frames and
  timing). Layers blit in integer pixels; parallax uses the camera's sub-pixel position rounded
  per layer so nothing shimmers.
- Time of day and weather as palette ramps applied per layer (dawn/day/dusk/night; rain, snow,
  ash) with a particle layer (rain lines, leaves, embers, fireflies) that respects reduced motion.
- Foreground silhouettes with a subtle sway; light sources (lantern, moon) as additive sprites.
- A region's battle, dialogue, Hearth and map views share its scenery file with different camera
  framing.

## 2. Style bible (`docs/ART_BIBLE.md`)

Resolution and scaling rules; the palette and how to extend it per region (3 accent colours per
region, never more); character proportions; outline rules; what reads at 320×180 (detail
budgets: a background has at most 4 planes and 6 animated props); UI chrome; VFX vocabulary
(the cast sequence from the design doc); a page of references described in words (no copying).

## 3. The generative pipeline (`tools/art/`, `docs/ART_PIPELINE.md`)

- **Style anchor set:** 6–10 reference images generated once and approved by the team; every later
  prompt references them. A written prompt template per asset type (region background, portrait
  emotion, prop) lives in `docs/ART_PROMPTS.md` and is versioned like code.
- **Per-layer generation:** backgrounds are generated as separate planes (sky, far, mid, near,
  foreground) with transparent masks, at 4–8x the target size, so parallax works.
- **Quantise and conform:** downscale with nearest/area filtering, quantise to the 32-colour
  palette plus the region's 3 accents, apply the outline rules, and reject any image with stray
  colours or anti-aliasing fringes. A side-by-side tool shows generated vs conformed.
- **Consistency check:** a script compares palette histogram and edge density against the anchor
  set and flags outliers for regeneration.
- **Portraits:** generated per layer option and emotion from the creator's choices (prompt 06),
  conformed the same way; a contact sheet per character to review consistency at a glance.
- Every generated asset records its prompt, seed and model in a sidecar JSON for regeneration.

## 4. Placeholders

Procedural generators for every Act 1 region using the layer system (the current glade becomes
the first), each with day/night and one weather, so the game is playable end to end before the
generated art is conformed. Export each as PNG layers at the generation size: they double as the
layout masks that the per-layer generation step (§3) is asked to respect.

## 5. Asset pipeline

`tools/import_scenery.py` validates layer sizes, palette compliance and prop frame counts;
`docs/ART_PIPELINE.md` gains the scenery and generative sections.

## Tests I expect

- Layer composition is deterministic; parallax rounding never produces a one-pixel gap.
- Time-of-day ramp maps every palette colour; reduced motion disables particles and sway.
- Every Act 1 region loads from data with placeholders; the validator rejects a bad layer.
- The conform step produces only palette colours; the consistency check flags a deliberately
  off-style fixture; a sidecar JSON exists for every generated file.
