# The Automaton

A query generator that drifts (prompt 09 §3, `docs/story/05_automaton_and_null.md`). It is not
a language model and uses no network: `magic/automaton.py` fills a template per *shape* from the
database's real schema. Numbers: `data/automaton.json`; its trial: `data/guardians/automaton.json`.

## Asking

F9 opens "ask the Automaton". In its trial it drafts the round's task at once; once it has
joined the party it offers a small structured menu in every fight: shape (filter, sort, join,
aggregate, write), table, column, a value from that column's real values, a limit. The draft
goes into the editor for editing. Casting it unedited is allowed. The menu has no free text on
purpose: what is asked is always clear, so a slip can always be seen.

## Drift

With probability `drift_rate` (multiplied by `1 - specificity_discount x specificity`: a request
spelled out in full leaves less to guess) a draft carries exactly one slip: the wrong column, the
wrong table, an off-by-one comparison (`>` for `>=`), a missing join condition, a LIMIT one row
short. Never a syntax error, never forbidden SQL. The battle judges the next cast against the
draft: edited to reach the intended result, it is a correction (the rate falls by
`correction_step`); cast as drafted with a slip in it, it is blind trust (the rate rises by
`blind_step`, and the Grimoire says what was asked and what it wrote). The rate is saved
(`state.story["automaton"]`) and shown above the Grimoire.

## The trial

The Automaton cannot be hurt. Each round has a task (`tasks`): ask it, read the draft against the
task, fix the slip, cast. `corrections_to_win` corrections win the trial and it joins the party;
`by_hand_to_win` right answers typed without asking also end it, the slow way. Its own attacks
drift too (`own_drift`: it asks for `power >= strike_power` and sometimes writes `>`, which
selects nothing). Balance (sim): a competent reader wins about 70% of first attempts; a witch who
casts every draft unread loses more often; attacking alone never wins.
