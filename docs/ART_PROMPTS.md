# Art prompts (versioned like code)

Templates for the generative pipeline (prompt 10 §3, `docs/ART_PIPELINE.md`). Every generated file
records the template id and version it used in its sidecar JSON (`tools/art/sidecar.py`). Change a
template by adding a new version; never edit one that has been used.

## Style anchors

A set of 6-10 images generated once and approved by the team (`assets/art/anchors/`). Every
prompt below references them ("in the style of the anchors"). The consistency check
(`tools/art/consistency.py`) compares every new image with them.

## region_plane v1

> A {plane} plane of {region}: {description}. Night, viewed from a low angle. Flat shapes with
> soft painterly shading, limited palette ({accents} accents over dusky violets and greens), no
> text, no characters, transparent background above the {plane}'s silhouette. Wide, 1472x720.
> Respect the layout mask: keep the silhouette's top edge within the mask.

- `plane`: sky, far, mid, near or front. `description`: from `docs/story/02_world.md`.
- Generate each plane separately with its mask (`assets/scenery/<region>/<plane>.png`), so
  parallax works.

## portrait_emotion v1

> A head-and-shoulders portrait of {who}, {look}, feeling {emotion}, facing the viewer, square,
> flat colour with one level of shading, thick dark outline, plain cream background.

- One per layer option and emotion from the creator's choices (prompt 6); conformed the same way;
  reviewed on the contact sheet (`tools/art/contact_sheet.py`).

## prop v1

> A single {prop} for a {region} scene, three-quarter view, flat colour, dark outline,
> transparent background, {frames} frames of a {loop} animation in a row.
