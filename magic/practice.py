"""The practice loop between guardians (prompt 08 §4, plan §5.3-5.4): puzzles checked by result.

How it works: a puzzle (data/puzzles/<region>.json) is a small local database, a question and a
goal. The player answers with any query; the puzzle runs it through the guard on a fresh,
hardened copy of its tables and compares the *result* with the result of the puzzle's own
reference query, never the text. So any query that reaches the answer is right, and a puzzle
can never be passed by typing the "expected" words.

Goals (goal.type), judged on the whole shape (compare(): rows, columns, duplicates; aliases
free unless goal.names asks for one), on the puzzle's tables and on each of its variants:
- value: one row, one value, the reference's.
- set: the reference's rows, in any order (goal.match "key": only column goal.key counts).
- sequence: the same rows, ordered by goal.key as the reference is (ORDER BY: the Scattered
  Library's puzzles, where the order is the answer).
- some: any goal.count rows of the reference's pool (nobody asked for an order).
- contains (query golf): the result holds every reference value of goal.key; the score is the
  rows returned and the MP those rows would cost (rows naming a spell of the costs table), and
  the companion's own query sets the par. Golf never measures time or keystrokes.
- after (Act 2's writes): the answer may write (INSERT, UPDATE, DELETE, a transaction, a
  view). It runs on a fresh copy, then goal.check (a SELECT) reads the world it left; the
  reference write runs on another copy, and the two worlds must read the same (rows in any
  order). So any write that leaves the right world is right, and a write that touches one row
  too many is not. goal.repeat runs the write again: adding the same names twice is wrong.

Kinds: scrying (which chest, which path), riddle (a gate asks for a number or a name), cloze
(a query carved with one blank, ____, that the player fills in), request (a villager's task),
golf (a companion's challenge), proof (one per guardian, open once it is beaten: new data, a
number to predict, and a why; solved alone it earns the learning medal), quest (the Hearth's notice board, with a reward), and the
Dummy's daily board (generated from a seed, no stakes). A wrong answer costs a little Fatigue
(rise.wrong_answer) and climbs the hint ladder; after reveal_after wrong answers the reference
query is shown, so nothing here ever blocks the way.

Must not: never import pygame; never read the clock (the daily seed comes from the caller);
never use a battle's rng; never write to the save except through solve().

STATUS: puzzles by result (value, set, sequence, contains, after), exact shape, variants, first
difference, try vs hand in, cloze, golf par, hints, reveal then variant, assisted solves, rewards,
the Dummy's daily board.
"""

from __future__ import annotations

import itertools
import json
import random
import sqlite3
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import sqlglot
from sqlglot import exp

from magic import guard
from magic.db import DATA_DIR, insert_rows, read_csv
from magic.guard import Miscast

PUZZLE_DIR = DATA_DIR / "puzzles"
BLANK = "____"


# ------------------------------------------------------------------ loading

def _table_rows(spec: dict) -> tuple[list[str], list[dict]]:
    if "csv" in spec:
        rows = read_csv(PUZZLE_DIR / spec["csv"])
        return (list(rows[0].keys()) if rows else spec.get("columns", [])), rows
    columns = spec["columns"]
    return columns, [dict(zip(columns, row)) for row in spec["rows"]]


def _sql_type(values) -> str:
    kinds = {type(v) for v in values if v is not None}
    if not kinds:
        return ""                     # an empty table: no affinity, values stay as written
    if kinds <= {int}:
        return "INT"
    if kinds <= {int, float}:
        return "REAL"
    return "TEXT"


def build_tables(tables: dict) -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    add_tables(conn, tables)
    return conn


def add_tables(conn: sqlite3.Connection, tables: dict) -> None:
    """Create tables from data ({"columns", "rows"} or {"csv"}) in an existing database."""
    for name, spec in tables.items():
        columns, rows = _table_rows(spec)
        cols = ", ".join(f'"{c}" {_sql_type([r.get(c) for r in rows])}' for c in columns)
        conn.execute(f'CREATE TABLE "{name}" ({cols})')
        insert_rows(conn, name, rows)
    conn.commit()


@dataclass
class Puzzle:
    id: str
    kind: str                       # scrying | riddle | cloze | request | golf | quest | board
    concept: str                    # the technique it exercises (data/concepts.json)
    region: str
    tables: dict                    # name -> {"columns", "rows"} or {"csv"}
    goal: dict
    reference: str                  # the puzzle's own query: its result is the answer
    speaker: str = "Grimoire"
    template: str | None = None     # cloze: the carved query, with one ____
    draft: str = ""                 # what the editor starts with
    hints: int = 2                  # hint keys practice.<id>.hint.1..n
    reveal_after: int = 3
    reward: dict = field(default_factory=dict)
    text_args: dict = field(default_factory=dict)   # the daily board fills its question
    variants: list = field(default_factory=list)    # other copies of the data: SQL patches
    before: bool = False            # one of the short warm-ups open before the guardian
    proof: bool = False             # the guardian's proof: solved alone, it earns the medal
    path: bool = False              # on the suggested path though it is not a warm-up
    prior: bool = False             # prepares the concept without using it: no level is earned
    predict: str | None = None      # SQL for the number she is asked to guess first
    why: int | None = None          # the right answer (1-3) of the question asked after

    @property
    def title_key(self) -> str:
        return f"practice.{self.id}.title" if self.kind != "board" else "practice.board.title"

    @property
    def prompt_key(self) -> str:
        return f"practice.{self.id}.prompt" if self.kind != "board" else \
            f"practice.board.{self.goal['template']}"

    def hint_key(self, n: int) -> str:
        return f"practice.{self.id}.hint.{n}" if self.kind != "board" else \
            f"practice.board.hint.{n}"

    @property
    def answer_sql(self) -> str:
        """The query shown as the answer: for "some", the pool cut to the number asked."""
        if self.goal["type"] == "some":
            return f"{self.reference} LIMIT {self.goal['count']}"
        return self.reference

    def prediction(self, patches=()) -> int | None:
        """The number the desk asks her to guess before she writes, on this copy of the data."""
        return self._tables(patches).execute(self.predict).fetchone()[0] if self.predict else None

    def dataset(self, index: int) -> list[str]:
        """The SQL that turns the puzzle's tables into copy `index` (0: the tables as given)."""
        return list(self.variants[index - 1]) if 0 < index <= len(self.variants) else []

    def _tables(self, patches=()) -> sqlite3.Connection:
        conn = build_tables(self.tables)
        for sql in patches:                        # the puzzle's own data, not a cast
            conn.execute(sql)
        conn.commit()
        return conn

    def connect(self, patches=()) -> sqlite3.Connection:
        return guard.harden(self._tables(patches))

    def query_for(self, answer: str) -> str:
        """The query an answer stands for: a cloze fills its blank, the rest are queries."""
        if self.template is not None:
            return self.template.replace(BLANK, answer.strip())
        return answer

    def expected(self, patches=()) -> tuple[list[str], list[tuple]]:
        conn = self._tables(patches)
        if self.goal["type"] == "after":
            return self.world_after(conn, self.reference)
        cursor = conn.execute(self.reference)
        return [d[0] for d in cursor.description], cursor.fetchall()

    def world_after(self, conn: sqlite3.Connection, sql: str, then=(),
                    times: int | None = None) -> tuple[list[str], list[tuple]]:
        """Run a write (through the guard, as a cast), then read the world with goal.check.
        `then` is the puzzle's own SQL run after the write (a view must follow its table);
        goal.repeat runs the write that many times (an INSERT must not add a name twice)."""
        conn.isolation_level = None                # the cast decides its own transactions
        for _ in range(times or self.goal.get("repeat", 1)):
            guard.run_query(conn, sql)
        try:
            for step in then:
                conn.execute(step)
            cursor = conn.execute(self.goal["check"])
        except sqlite3.Error:                      # the answer dropped what the check reads
            return [], []
        return [d[0] for d in cursor.description], cursor.fetchall()

    def after_checks(self, sql: str, patches=()) -> "Difference | None":
        """What a write puzzle asks beyond the rows: the kind of object made (a view, not a
        table that only looks like one), and that the world still reads right after the
        puzzle's own changes (goal.then: a view follows its table, a copy does not)."""
        goal = self.goal
        for name, kind in goal.get("objects", {}).items():
            conn = self.connect(patches)
            self.world_after(conn, sql)
            found = conn.execute("SELECT type FROM sqlite_master WHERE lower(name) = lower(?)",
                                 (name,)).fetchone()
            if found is None or found[0] != kind:
                return Difference("practice.diff.object", {"name": name, "kind": kind.upper()})
        if goal.get("then"):
            ref_columns, ref_rows = self.world_after(self._tables(patches), self.reference,
                                                     goal["then"])
            columns, rows = self.world_after(self.connect(patches), sql, goal["then"])
            diff = compare({"type": "set"}, ref_columns, ref_rows, columns, rows)
            if diff is not None:
                return Difference("practice.diff.follows")
        return None


def load(region: str) -> list[Puzzle]:
    path = PUZZLE_DIR / f"{region}.json"
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    shared = data.get("tables", {})
    out = []
    for p in data["puzzles"]:
        tables = {name: shared[name] for name in p.get("tables", [])}
        tables.update(p.get("own_tables", {}))
        out.append(Puzzle(p["id"], p["kind"], p["concept"], data["region"], tables, p["goal"],
                          p["reference"], p.get("speaker", "Grimoire"), p.get("template"),
                          p.get("draft", ""), p.get("hints", 2), p.get("reveal_after", 3),
                          p.get("reward", {}), variants=p.get("variants", []),
                          before=bool(p.get("before")), proof=bool(p.get("proof")),
                          path=bool(p.get("path")), prior=bool(p.get("prior")),
                          predict=p.get("predict"), why=p.get("why")))
    return out


def regions() -> list[str]:
    return sorted(p.stem for p in PUZZLE_DIR.glob("*.json") if not p.stem.startswith("_")
                  and p.stem != "dummy_board")


def concepts() -> list[dict]:
    """The concept map in story order (data/concepts.json): region, guardian, concept."""
    with open(DATA_DIR / "concepts.json", encoding="utf-8") as f:
        return json.load(f)["concepts"]


def is_warm_up(puzzle: Puzzle, beaten) -> bool:
    """One of the short exercises open before a guardian that still waits."""
    return puzzle.before and _guardian_of(puzzle.region) not in set(beaten)


def _guardian_of(region: str) -> str | None:
    return next((c["guardian"] for c in concepts() if c["region"] == region), None)


def available(beaten, open_regions=()) -> list[tuple[Puzzle, str | None]]:
    """What the notice board offers, in story order, each with the concept it still needs, or
    None when every technique it uses has been taught (audit: practice came only after a
    guardian, all at once). A region she can walk to now (open_regions, magic/worldmap) opens
    its warm-ups (`before`); the rest opens once its guardian is beaten. A warm-up introduces
    its own region's idea, so it never needs it; a puzzle whose concept comes later stays on
    the board, optional, marked with what it needs."""
    beaten, open_regions = set(beaten), set(open_regions)
    order = concepts()
    taught = {"SELECT"} | {c["id"] for c in order if c["guardian"] in beaten}
    out = []
    for c in order:
        done = c["guardian"] in beaten
        if not done and c["region"] not in open_regions:
            continue
        for p in load(c["region"]):
            if done or p.before:
                known = p.concept in taught or (p.before and p.concept == c["id"])
                out.append((p, None if known else p.concept))
    return out


def board(state) -> list[tuple[Puzzle, str | None]]:
    """The notice board of a save: what available() offers in the regions she can reach."""
    from magic import worldmap
    return available(state.beaten, worldmap.unlocked(state) | {FIRST_REGION})


def suggested(state) -> Puzzle | None:
    """What to do next at the board: the farm, a beaten guardian's proof, then the warm-ups of
    the guardians ahead. Everything else is optional."""
    solved = set(state.story.get("solved", []))
    return next((p for p, needs in board(state) if p.id not in solved and needs is None and
                 (p.path or p.proof or is_warm_up(p, state.beaten))), None)


def review(state, day: int) -> Puzzle | None:
    """A technique solved alone some days ago, asked again: the guardian's proof (or, before
    the proof is open, a puzzle of the same concept she has solved)."""
    from story import learning
    solved = set(state.story.get("solved", []))
    here = [p for p, _ in board(state)]
    for concept in learning.due(state.story, day):
        mine = [p for p in here if p.concept == concept and not p.prior and p.kind != "cloze"]
        for p in sorted(mine, key=lambda p: (not p.proof, p.id not in solved)):
            return p
    return None


FIRST_REGION = "asteria"             # its warm-ups are open even before the tutorial is over


def find(puzzle_id: str) -> Puzzle:
    for region in regions():
        for p in load(region):
            if p.id == puzzle_id:
                return p
    raise KeyError(puzzle_id)


# ------------------------------------------------------------------ checking

def _same(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and \
            not isinstance(a, bool) and not isinstance(b, bool):
        return abs(a - b) < 1e-6
    return a == b


def _column(columns: list[str], rows: list[tuple], key: str) -> list:
    names = [c.lower() for c in columns]
    if key.lower() not in names:
        return []
    i = names.index(key.lower())
    return [row[i] for row in rows]


def _cell(value):
    """A value as the judge compares it: 35 and 35.0 are the same number; text is exact."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return ("n", round(float(value), 6))
    if value is None:
        return ("z",)
    return ("s", value)


def _uncell(cells) -> list:
    return [c[1] if len(c) > 1 else None for c in cells]


def _bag(rows) -> Counter:
    return Counter(tuple(_cell(v) for v in row) for row in rows)


def _show(row) -> str:
    """One row, short, for a hint: (Esme, 15)."""
    cells = ["NULL" if v is None else str(v) for v in row]
    return cells[0] if len(cells) == 1 else "(" + ", ".join(cells) + ")"


@dataclass
class Difference:
    """The first concrete difference between an answer and the goal: a key and its params."""
    key: str
    params: dict = field(default_factory=dict)


def _projection(ref_columns, ref_rows, columns, rows) -> tuple[int, ...] | None:
    """Which of the answer's columns, in which order, hold the reference's columns. Names do
    not matter (an alias is free), values do: the rows must match as a bag."""
    width = len(ref_columns)
    if len(columns) < width:
        return None
    want = _bag(ref_rows)
    names = [c.lower() for c in columns]
    first = tuple(names.index(c.lower()) for c in ref_columns if c.lower() in names)
    tries = itertools.permutations(range(len(columns)), width)
    if len(first) == width:                               # same names: try that first
        tries = itertools.chain([first], tries)
    for n, order in enumerate(tries):
        if n > 5000:                                      # a very wide answer: give up kindly
            break
        if _bag([tuple(row[i] for i in order) for row in rows]) == want:
            return order
    return None


@dataclass
class Verdict:
    correct: bool
    columns: list[str]
    rows: list[tuple]
    hint: str | None = None          # the hint key to show after a wrong answer
    reveal: str | None = None        # the reference query, once it has been earned
    score: tuple[int, int] | None = None     # golf: (rows, MP)
    par: tuple[int, int] | None = None
    under_par: bool = False
    fatigue: float = 0.0             # how much this answer tired the witch
    first_solve: bool = False
    difference: "Difference | None" = None   # the first concrete difference, when wrong
    over_par: bool = False           # golf: the right spells in too heavy a bag
    assisted: bool = False           # solved after the reference was shown
    hinted: bool = False             # solved after a wrong answer (a hint was shown)
    fixed: str | None = None         # right after a wrong answer: the difference she got past
    variant: bool = False            # the desk now holds a copy with other data


def golf_score(puzzle: Puzzle, columns: list[str], rows: list[tuple]) -> tuple[int, int]:
    """Rows returned, and the MP they would cost: every row naming a spell of the puzzle's
    costs table pays that spell's mp_cost (the Rule of the Page, in practice)."""
    costs_table = puzzle.goal.get("costs")
    costs = {}
    if costs_table:
        cols, table_rows = _table_rows(puzzle.tables[costs_table])
        costs = {r["name"]: r.get("mp_cost") or 0 for r in table_rows}
    mp = 0
    for row in rows:
        for value in row:
            if isinstance(value, str) and value in costs:
                mp += costs[value]
                break
    return len(rows), mp


def compare(goal: dict, ref_columns, ref_rows, columns, rows) -> Difference | None:
    """None when the answer's result is the goal's; else the first difference that matters.

    The whole shape counts (audit: a list of seven names is not "the sender"): the same number
    of rows and columns, every row the reference has, duplicates included. Column names are
    free unless goal.names asks for them; the order of rows counts only for sequence goals
    (and then by goal.key, so rows tied on it may come in any order)."""
    kind = goal["type"]
    if kind == "some":                                    # any N rows of the pool
        if len(rows) != goal["count"]:
            return Difference("practice.diff.rows", {"want": goal["count"], "got": len(rows)})
        if len(columns) != len(ref_columns):
            return Difference("practice.diff.columns",
                              {"want": len(ref_columns), "got": len(columns)})
        pool = _bag(ref_rows)
        for order in itertools.permutations(range(len(columns))):
            if not _bag([tuple(row[i] for i in order) for row in rows]) - pool:
                return None
        return Difference("practice.diff.extra_row", {"row": _show(rows[0])})
    if kind == "contains":                                # golf: score decides the rest
        key = goal["key"]
        want = set(_column(ref_columns, ref_rows, key))
        got = set(_column(columns, rows, key))
        if not want <= got:
            missing = sorted(map(str, want - got))[:1]
            return Difference("practice.diff.missing_row", {"row": missing[0] if missing else "?"})
        return None
    if ref_rows and not rows:
        return Difference("practice.diff.empty")
    if goal.get("match") == "key":                        # only goal.key counts (any columns)
        key = goal["key"]
        if key.lower() not in [c.lower() for c in columns]:
            return Difference("practice.diff.name", {"name": key})
        return compare({"type": kind, "key": key}, [key], [(v,) for v in
                       _column(ref_columns, ref_rows, key)], [key],
                       [(v,) for v in _column(columns, rows, key)])
    for name in goal.get("names", ()):
        if name.lower() not in [c.lower() for c in columns]:
            return Difference("practice.diff.name", {"name": name})
    if len(columns) != len(ref_columns) and not (goal.get("extra_columns") and
                                                 len(columns) > len(ref_columns)):
        return Difference("practice.diff.columns", {"want": len(ref_columns), "got": len(columns)})
    if len(rows) != len(ref_rows):
        return Difference("practice.diff.rows", {"want": len(ref_rows), "got": len(rows)})
    order = _projection(ref_columns, ref_rows, columns, rows)
    if order is None:
        names = [c.lower() for c in columns]
        guess = tuple(names.index(c.lower()) if c.lower() in names else i
                      for i, c in enumerate(ref_columns)) if len(columns) >= len(ref_columns) \
            else tuple(range(len(columns)))
        got = _bag([tuple(row[i] for i in guess if i < len(row)) for row in rows])
        want = _bag(ref_rows)
        extra = list((got - want).elements())
        missing = list((want - got).elements())
        if extra:
            return Difference("practice.diff.extra_row", {"row": _show(_uncell(extra[0]))})
        if missing:
            return Difference("practice.diff.missing_row", {"row": _show(_uncell(missing[0]))})
        return Difference("practice.diff.values")
    if kind == "sequence":
        key = goal.get("key")
        names = [c.lower() for c in ref_columns]
        k = names.index(key.lower()) if key and key.lower() in names else None
        got_rows = [tuple(row[i] for i in order) for row in rows]
        if k is not None:
            same = all(_same(a[k], b[k]) for a, b in zip(got_rows, ref_rows))
        else:
            same = [tuple(map(_cell, r)) for r in got_rows] == [tuple(map(_cell, r))
                                                               for r in ref_rows]
        if not same:
            return Difference("practice.diff.order")
    return None


def judge(puzzle: Puzzle, columns: list[str], rows: list[tuple]) -> bool:
    """The answer's result against the reference's, on the puzzle's own tables."""
    ref_columns, ref_rows = puzzle.expected()
    return compare(puzzle.goal, ref_columns, ref_rows, columns, rows) is None


def reads_a_table(sql: str) -> bool:
    try:
        trees = [t for t in sqlglot.parse(sql, read="sqlite") if t is not None]
    except Exception:
        return True                                       # not ours to judge: the guard did
    return any(tree.find(exp.Table) is not None for tree in trees)


class Attempt:
    """One go at a puzzle: tries (free), answers, wrong answers, hints, the reveal."""

    def __init__(self, puzzle: Puzzle, fatigue=None, solved: set[str] | None = None,
                 start: int = 0):
        """`start`: how many times this puzzle was done before; each go opens on the next copy
        of the data, so a proof done again is not the same numbers again."""
        self.puzzle = puzzle
        self.fatigue = fatigue                 # magic.fatigue.Fatigue, or None (no stakes)
        self.wrong = 0
        self.tries = 0
        self.solved = False
        self.revealed = False                  # the reference was shown: a success is assisted
        self.variant = start % (len(puzzle.variants) + 1)      # the copy on the desk
        self.last_wrong: str | None = None     # the difference of the last wrong answer
        self.already = bool(solved and puzzle.id in solved)

    def _run(self, sql: str, runes, patches) -> tuple[list[str], list[tuple]]:
        if self.puzzle.goal["type"] == "after":    # a write puzzle reads the world it leaves
            return self.puzzle.world_after(self.puzzle.connect(patches), sql)
        if runes.kind != "read":
            raise Miscast("practice.read_only")
        return guard.run_query(self.puzzle.connect(patches), sql)

    def try_(self, text: str) -> tuple[list[str], list[tuple]]:
        """Probar: run the query on a fresh copy and show what it returns. No judgement, no
        Fatigue, no reward: a hypothesis is free to test. Raises Miscast like answer()."""
        sql = self.puzzle.query_for(text)
        runes = guard.inspect(sql)
        self.tries += 1
        return self._run(sql, runes, self.puzzle.dataset(self.variant))

    def check(self, sql: str, runes) -> tuple[list[str], list[tuple], Difference | None]:
        """The answer on every copy of the data the puzzle has (its own, then its variants):
        a query that is right only by chance on one copy is not right."""
        p = self.puzzle
        shown = None
        order = [self.variant] + [i for i in range(len(p.variants) + 1) if i != self.variant]
        for n, index in enumerate(order):
            patches = p.dataset(index)
            columns, rows = self._run(sql, runes, patches)
            if shown is None:
                shown = (columns, rows)
            ref_columns, ref_rows = p.expected(patches)
            diff = compare(p.goal, ref_columns, ref_rows, columns, rows)
            if diff is None and p.goal["type"] == "after":
                diff = p.after_checks(sql, patches)
            if diff is not None and p.goal.get("repeat"):
                once = self.puzzle.world_after(self.puzzle.connect(patches), sql, times=1)
                if compare(p.goal, *p.world_after(p._tables(patches), p.reference, times=1),
                           *once) is None:         # right the first time, wrong the second
                    return shown[0], shown[1], Difference("practice.diff.repeat")
            if diff is not None:
                if n > 0:                          # right here, wrong when the data changes
                    diff = Difference("practice.diff.by_chance", {
                        "want": _show(ref_rows[0]) if ref_rows else "-",
                        "got": _show(rows[0]) if rows else "-"})
                return shown[0], shown[1], diff
        return shown[0], shown[1], None

    def answer(self, text: str) -> Verdict:
        """Entregar: judge the answer. Raises Miscast for a query the guard refuses (free: a
        miscast is not an answer)."""
        sql = self.puzzle.query_for(text)
        runes = guard.inspect(sql)
        p = self.puzzle
        if p.goal["type"] != "after" and runes.kind != "read":
            raise Miscast("practice.read_only")
        columns, rows, diff = self.check(sql, runes)
        if diff is None and reads_a_table(p.reference) and not reads_a_table(sql):
            diff = Difference("practice.diff.typed")     # SELECT 35: read it, do not type it
        for technique in p.goal.get("requires", ()):
            if diff is None and technique not in runes:
                diff = Difference("practice.diff.requires", {"technique": technique})
        verdict = Verdict(diff is None, columns, rows)
        verdict.difference = diff
        if p.kind == "golf":
            verdict.score = golf_score(p, columns, rows)
            ref_cols, ref_rows = p.expected()
            verdict.par = golf_score(p, ref_cols, ref_rows)
            verdict.under_par = verdict.correct and verdict.score <= verdict.par
            if verdict.correct and not verdict.under_par:
                # The right spells, a heavy bag: golf is about the bag, so it is not done yet.
                verdict.correct, verdict.over_par = False, True
                return verdict
        if verdict.correct:
            verdict.first_solve = not self.solved and not self.already
            verdict.assisted = self.revealed
            verdict.hinted = self.wrong > 0        # a hint came after a wrong answer
            verdict.fixed, self.last_wrong = self.last_wrong, None
            self.solved = True
            return verdict
        self.wrong += 1
        self.last_wrong = diff.key
        if self.fatigue is not None and p.kind != "board":
            verdict.fatigue = self.fatigue.rise("wrong_answer")
        if self.wrong <= p.hints:
            verdict.hint = p.hint_key(self.wrong)
        if self.wrong >= p.reveal_after and not self.revealed:
            verdict.reveal = p.answer_sql
            self.revealed = True
            if p.variants:                         # Reintentar: the same idea on other data
                self.variant = (self.variant + 1) % (len(p.variants) + 1)
                verdict.variant = True
        return verdict


def record(state, puzzle: Puzzle, verdict: Verdict, day: int = 0) -> None:
    """A wrong answer goes in the learning record; so does the day an answer was shown."""
    from story import learning
    learning.attempt(state.story, puzzle.concept, False, day=day)
    if verdict.reveal:
        state.story.setdefault("shown", {})[puzzle.id] = day


def explain(state, puzzle: Puzzle, verdict: Verdict, choice: int) -> bool:
    """The why asked after a proof. Right at the first go, after solving it alone: the medal."""
    from story import learning
    right = choice == puzzle.why
    if right and puzzle.proof and not (verdict.assisted or verdict.hinted):
        learning.note(state.story, puzzle.concept, "applied")
    return right


def solve(state, puzzle: Puzzle, verdict: Verdict, day: int = 0) -> dict:
    """Record a solved puzzle in the save and pay its reward once. Golf keeps the best score.
    `day` is the caller's day number: an answer shown today still counts as help today."""
    story = state.story
    verdict.assisted = verdict.assisted or story.get("shown", {}).get(puzzle.id) == day
    done = story.setdefault("times", {})
    done[puzzle.id] = done.get(puzzle.id, 0) + 1
    solved = story.setdefault("solved", [])
    paid: dict = {}
    from story import learning
    helped = verdict.assisted or puzzle.kind == "cloze" or verdict.hinted
    paid["recalled"] = learning.attempt(story, puzzle.concept, True, not helped and not puzzle.prior,
                                        verdict.fixed, day)
    if not paid["recalled"]:
        del paid["recalled"]
    risen = None if puzzle.prior else \
        learning.note(story, puzzle.concept, "helped" if helped else "autonomous")
    if risen:
        paid["learning"] = (puzzle.concept, risen)
    if verdict.assisted:                           # solved after the reveal: kept apart
        assisted = story.setdefault("assisted", [])
        if puzzle.id not in assisted:
            assisted.append(puzzle.id)
    elif puzzle.id in story.get("assisted", []):   # later solved alone: it is the player's now
        story.setdefault("autonomous", []).append(puzzle.id)
    if puzzle.id not in solved:
        solved.append(puzzle.id)
        reward = puzzle.reward
        if reward.get("coins"):
            from magic.battle import EXPLORATION
            purse = EXPLORATION["coins"]["start"] if state.coins is None else state.coins
            state.coins = purse + reward["coins"]
            paid["coins"] = reward["coins"]
        if reward.get("items"):
            from magic.battle import earned_satchel
            satchel = dict(state.inventory if state.inventory is not None
                           else earned_satchel("knight" if "slime" in state.beaten else "slime"))
            for name, qty in reward["items"].items():
                satchel[name] = satchel.get(name, 0) + qty
            state.inventory = satchel
            paid["items"] = dict(reward["items"])
    keep_score(state, puzzle, verdict)
    return paid


def keep_score(state, puzzle: Puzzle, verdict: Verdict) -> None:
    """Golf keeps the best bag the player ever carried, over par or not."""
    if verdict.score is None:
        return
    best = state.story.setdefault("golf", {})
    old = best.get(puzzle.id)
    if old is None or tuple(verdict.score) < tuple(old):
        best[puzzle.id] = list(verdict.score)


# ------------------------------------------------------------------ the Dummy's board

def daily(seed: int) -> Puzzle:
    """The Training Dummy's challenge for a day: a small seeded table and a goal. The caller
    passes the seed (a date as YYYYMMDD); the same seed always gives the same board."""
    with open(PUZZLE_DIR / "dummy_board.json", encoding="utf-8") as f:
        spec = json.load(f)
    rng = random.Random(seed)                       # its own generator: no battle, no visuals
    names = rng.sample(spec["names"], spec["rows"])
    colours = spec["colours"]
    lo, hi = spec["weight"]
    weights = rng.sample(range(lo, hi + 1), spec["rows"])     # all different: no ties
    rows = [[i + 1, name, weights[i], rng.choice(colours)] for i, name in enumerate(names)]
    template = rng.choice(spec["templates"])
    colour = rng.choice(sorted({r[3] for r in rows}))
    weight = sorted(r[2] for r in rows)[len(rows) // 2]
    args = {"colour": colour, "weight": weight}
    tables = {"crates": {"columns": ["id", "name", "weight", "colour"], "rows": rows}}
    return Puzzle(f"board_{seed}", "board", template["concept"], "any", tables,
                  {"type": template["goal"], "key": template.get("key", "name"),
                   "template": template["id"]},
                  template["sql"].format(**args), "Training Dummy", None,
                  "SELECT * FROM crates", 2, 3, {}, args)
