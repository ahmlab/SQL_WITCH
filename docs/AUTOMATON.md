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

## NULL, the Voice of Doubt

The finale (`data/guardians/null.json`, `ai/null.py`). NULL has erased part of the truth in
`sea`: its `value` column has gaps, its `echo` column still remembers some of them. Each round
asks about the **whole** sea (`tasks`): which rows are NULL (`value IS NULL`), what every row
really says (`COALESCE`, `IFNULL` or `CASE`: any query with the right result), which rows hold
an empty text and not a NULL (`value = ''`). The Automaton drafts it with its drift raised by
NULL's doubt (`doubt_drift`): it may write `= NULL`, forget COALESCE, swap its two columns or
take an empty text for a NULL. Three answers win, by corrected drafts or by hand; but NULL's
N-gram (`ai/ngram.py`), trained on the run's whole log, predicts the technique signature the
witch will type next, and a hand-typed query it predicted is reflected (`reflect_damage`, no
progress). It cannot predict a well-directed request.

**An answer must be right on other rows too.** `other_rows` is a list of UPDATEs that make a
copy of the data where other rows went blank; the battle runs her query and the task's own on
that copy as well. `SELECT id FROM sea WHERE id IN (1, 3, 5, 6)` is right today and wrong there,
and the Grimoire says it was luck. The Automaton's trial has its own `other_rows`.

Its lines are built from the player's real run (`story/null_lines.py`): the technique written
most, the favourite query, the overflows, the miscasts, a table never opened, the number of
queries typed by hand. Playtime and Fatigue are never used. The last blow is the player's own
first query from the Codex. Balance (sim): competent about 67%, attack-only 0%. Trick: fill the
whole sea at once (`UPDATE sea SET value = echo`) and there is nothing left to doubt.


## NULL's sea and fair credit (audit, Dec 2026)

The sea mixes four kinds of row so one habit does not answer them all: a NULL with an echo, an
empty text `''` (not NULL: COALESCE keeps it), a value already there (`'read'`, its echo NULL)
and a NULL whose echo is NULL too (COALESCE of two NULLs stays NULL). The round's request is
written on screen before F9. Credit stays separate:
corrected drafts and queries by hand count apart, and an unedited draft whose slip changes
nothing on those rows is judged "trusted", not "blind" (`magic/automaton.judge`).
