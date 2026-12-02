# Prompt 12 — Juice and feel: excitement on every keystroke

Read `docs/plan/00_MASTER_PLAN.md` pillar 6 and the cast sequence in the design PDF §7.3. The
school build has typing notes and a hit flash. This prompt makes writing a query feel like
casting a spell, without turning it into a typing game: nothing here rewards speed.

---

## 0. Read and report

Read `engine/textinput.py`, `engine/grimoire.py`, `engine/fx.py` (or wherever effects live), the
audio events and the animation controller. Report in 10 lines what feedback exists per keystroke,
per keyword, per cast, per result, and what is missing. Stop.

## 1. Per keystroke

- Ink: letters appear with a one-frame darker "wet" state and a tiny splash particle; backspace
  smudges. The quill cursor tilts in the typing direction.
- Sound: keep the pentatonic scale; keyword completion plays the chord; a finished clause
  (`FROM x`, `WHERE …`) plays a short resolve.
- Runes: when a keyword completes, it glows and emits 3–5 particles of its colour; the Codex icon
  pulses the first time a technique is used in a run.

## 2. Per cast (the sequence)

Incantation (keywords light in order with notes) → ink (rows write themselves, with the sound)
→ release (castable rows lift and fly as projectiles of their element; the protagonist's `cast`
animation frame event fires them) → overflow (unread rows drip as grey ink, MP drains in step
with a descending fizz) → impact (flash, number, shake, hit-stop on crit; super-effective gets a
larger number and a two-tone chord; immune gets a dull thud and a visible "0"). Writes get their
own beats: inserted rows slide onto the page, updates flip like tiles, deletes burn away.

## 3. Per moment

Focus glow on the page edge; Fatigue blur; the Rewind page flips backwards with a tape-rewind
sound; the Invitation (a guardian's technique) rings the page; Scroll saving stamps a seal;
victory and defeat stings with the stem system; the Hearth fire crackle; letter paper sounds.

## 4. Constraints

Every effect respects reduced motion and flash toggles; nothing is longer than the current
animation budget (a full cast sequence under 2.5 s, skippable with a key); all durations and
particle counts in `data/fx.json`; the simulator and tests run with effects off.

## Tests I expect

- Each effect fires on its event exactly once, is skippable, and is suppressed under reduced
  motion; the cast sequence total duration is within budget for a 4-row cast and a 12-row
  overflow; no effect consumes the battle `rng`.
