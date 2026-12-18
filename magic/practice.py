"""The practice loop between guardians (prompt 08 §4, plan §5.3-5.4): puzzles checked by result.

How it works: a puzzle (data/puzzles/<region>.json) is a small local database, a question and a
goal. The player answers with any query; the puzzle runs it through the guard on a fresh,
hardened copy of its tables and compares the *result* with the result of the puzzle's own
reference query, never the text. So any query that reaches the answer is right, and a puzzle
can never be passed by typing the "expected" words.

Goals (goal.type):
- value: the first cell of the result equals the reference's first cell.
- set: the values of column goal.key in the result are exactly the reference's (order free).
- sequence: the values of column goal.key are the reference's, in the same order (ORDER BY:
  the Scattered Library's puzzles, where the order is the answer).
- contains (query golf): the result holds every reference value of goal.key; the score is the
  rows returned and the MP those rows would cost (rows naming a spell of the costs table), and
  the companion's own query sets the par. Golf never measures time or keystrokes.
- after (Act 2's writes): the answer may write (INSERT, UPDATE, DELETE, a transaction, a
  view). It runs on a fresh copy, then goal.check (a SELECT) reads the world it left; the
  reference write runs on another copy, and the two worlds must read the same (rows in any
  order). So any write that leaves the right world is right, and a write that touches one row
  too many is not.

Kinds: scrying (which chest, which path), riddle (a gate asks for a number or a name), cloze
(a query carved with one blank, ____, that the player fills in), request (a villager's task),
golf (a companion's challenge), quest (the Hearth's notice board, with a reward), and the
Dummy's daily board (generated from a seed, no stakes). A wrong answer costs a little Fatigue
(rise.wrong_answer) and climbs the hint ladder; after reveal_after wrong answers the reference
query is shown, so nothing here ever blocks the way.

Must not: never import pygame; never read the clock (the daily seed comes from the caller);
never use a battle's rng; never write to the save except through solve().

STATUS: puzzles by result (value, set, sequence, contains, after), cloze, golf par, hints, reveal, rewards,
the Dummy's daily board.
"""

from __future__ import annotations

import json
import random
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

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

    def connect(self) -> sqlite3.Connection:
        return guard.harden(build_tables(self.tables))

    def query_for(self, answer: str) -> str:
        """The query an answer stands for: a cloze fills its blank, the rest are queries."""
        if self.template is not None:
            return self.template.replace(BLANK, answer.strip())
        return answer

    def expected(self) -> tuple[list[str], list[tuple]]:
        conn = build_tables(self.tables)
        if self.goal["type"] == "after":
            return self.world_after(conn, self.reference)
        cursor = conn.execute(self.reference)
        return [d[0] for d in cursor.description], cursor.fetchall()

    def world_after(self, conn: sqlite3.Connection, sql: str) -> tuple[list[str], list[tuple]]:
        """Run a write (through the guard, as a cast), then read the world with goal.check."""
        conn.isolation_level = None                # the cast decides its own transactions
        guard.run_query(conn, sql)
        try:
            cursor = conn.execute(self.goal["check"])
        except sqlite3.Error:                      # the answer dropped what the check reads
            return [], []
        return [d[0] for d in cursor.description], cursor.fetchall()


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
                          p.get("reward", {})))
    return out


def regions() -> list[str]:
    return sorted(p.stem for p in PUZZLE_DIR.glob("*.json") if not p.stem.startswith("_")
                  and p.stem != "dummy_board")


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


def judge(puzzle: Puzzle, columns: list[str], rows: list[tuple]) -> bool:
    goal = puzzle.goal
    ref_columns, ref_rows = puzzle.expected()
    if goal["type"] == "after":              # the same world, whatever order the rows come in
        return len(rows) == len(ref_rows) and sorted(map(repr, rows)) == sorted(map(repr, ref_rows))
    if goal["type"] == "value":
        return bool(rows) and bool(ref_rows) and _same(rows[0][0], ref_rows[0][0])
    key = goal["key"]
    want = set(_column(ref_columns, ref_rows, key))
    got = _column(columns, rows, key)
    if goal["type"] == "set":
        return bool(got) and set(got) == want and len(got) == len(want)
    if goal["type"] == "contains":
        return want <= set(got)
    if goal["type"] == "sequence":           # the same values, in the same order (ORDER BY)
        expected = _column(ref_columns, ref_rows, key)
        return bool(got) and len(got) == len(expected) and \
            all(_same(a, b) for a, b in zip(got, expected))
    raise ValueError(f"unknown goal type {goal['type']!r}")


class Attempt:
    """One go at a puzzle: answers, wrong answers, hints, the reveal."""

    def __init__(self, puzzle: Puzzle, fatigue=None, solved: set[str] | None = None):
        self.puzzle = puzzle
        self.fatigue = fatigue                 # magic.fatigue.Fatigue, or None (no stakes)
        self.wrong = 0
        self.solved = False
        self.already = bool(solved and puzzle.id in solved)

    def answer(self, text: str) -> Verdict:
        """Raises Miscast for a query the guard refuses (free: a miscast is not an answer)."""
        sql = self.puzzle.query_for(text)
        runes = guard.inspect(sql)
        if self.puzzle.goal["type"] == "after":    # a write puzzle reads the world it leaves
            columns, rows = self.puzzle.world_after(self.puzzle.connect(), sql)
        elif runes.kind != "read":
            raise Miscast("practice.read_only")
        else:
            columns, rows = guard.run_query(self.puzzle.connect(), sql)
        verdict = Verdict(judge(self.puzzle, columns, rows), columns, rows)
        if self.puzzle.kind == "golf":
            verdict.score = golf_score(self.puzzle, columns, rows)
            ref_cols, ref_rows = self.puzzle.expected()
            verdict.par = golf_score(self.puzzle, ref_cols, ref_rows)
            verdict.under_par = verdict.correct and verdict.score <= verdict.par
        if verdict.correct:
            verdict.first_solve = not self.solved and not self.already
            self.solved = True
            return verdict
        self.wrong += 1
        if self.fatigue is not None and self.puzzle.kind != "board":
            verdict.fatigue = self.fatigue.rise("wrong_answer")
        if self.wrong <= self.puzzle.hints:
            verdict.hint = self.puzzle.hint_key(self.wrong)
        if self.wrong >= self.puzzle.reveal_after:
            verdict.reveal = self.puzzle.reference
        return verdict


def solve(state, puzzle: Puzzle, verdict: Verdict) -> dict:
    """Record a solved puzzle in the save and pay its reward once. Golf keeps the best score."""
    story = state.story
    solved = story.setdefault("solved", [])
    paid: dict = {}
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
    if verdict.score is not None:
        best = story.setdefault("golf", {})
        old = best.get(puzzle.id)
        if old is None or tuple(verdict.score) < tuple(old):
            best[puzzle.id] = list(verdict.score)
    return paid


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
