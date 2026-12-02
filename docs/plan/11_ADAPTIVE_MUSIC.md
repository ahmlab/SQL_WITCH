# Prompt 11 — Adaptive music: stems, emotion states, leitmotifs

Read `docs/plan/00_MASTER_PLAN.md` pillars 5–6, `docs/MUSIC.md` (the six tracks and the danger
switch from the school build), `docs/story/02_world.md` (music moods per region) and
`docs/story/03_cast.md`. The story now needs music that *changes with the moment*, not one loop
per fight.

---

## 0. Read and report

Read `engine/audio.py`, `tools/make_music.py`, `assets/audio/sounds.json`, and how the danger
switch is triggered. Report in 10 lines how you will play several synchronised stems with
`pygame.mixer` channels (not `mixer.music`, which is one stream), and the memory cost. Stop.

## 1. Stems and states (`engine/audio.py`)

- A piece is a set of stems (drone, rhythm, lead, counter-lead, bells, choir) of identical length,
  started on the same tick on separate channels, each with its own volume envelope. A **music
  state** is a vector of stem gains. Transitions cross-fade gains over a configurable time, on a
  bar boundary where the piece declares bars.
- States per context: `explore`, `battle_calm`, `battle_tense`, `battle_danger` (the existing
  threshold), `battle_victory_sting`, `hearth_evening`, `hearth_night`, `letter`, `revelation`,
  `finale_direct` (the Automaton working), `finale_doubt` (NULL speaking).
- Triggers come from events the engine already emits (HP bands, integrity class, Fatigue band,
  dialogue stage directions `[music …]`, scene changes). Data-driven in `data/music.json`.

## 2. Leitmotifs

Each companion, the family, the Automaton and NULL get a short motif (4–8 notes) that appears in
their scenes' stems and is quoted in the finale. Document the motifs in `docs/MUSIC.md` as note
names so a human composer can take over later.

## 3. Composition (`tools/make_music.py`)

Keep the rules from the school build (modal, no clash with the typing notes, medieval palette,
60–80 s forms) and add: one piece per region with 4–6 stems; a Hearth suite (evening, night);
a letter theme (solo instrument); the finale pair (direct / doubt) built from the motifs; a
title theme. Work **one piece at a time** with a score sheet, as before; the team listens and
answers before the next.

## 4. Hand-over readiness

Every piece also exports a MIDI file (standard library `struct` is enough for a type-0 MIDI) so a
composer can rearrange it with real instruments. `sounds.json` can point at `.ogg` files of the
same stems; the engine does not care how they were made.

## Tests I expect

- Stems stay sample-aligned after 10 minutes of simulated play; cross-fades land on bar
  boundaries; no clicks at loop seams for every stem.
- State transitions follow the data for a scripted battle (calm → tense → danger → back).
- Each piece's note data avoids the forbidden pitch classes; loudness within 2 dB across pieces.
- MIDI export opens in a standard player (validate structure in a test).
