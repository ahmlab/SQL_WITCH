"""One battle, round by round (design doc 4.1). Shared by the terminal game and the window.

The battle is a small step machine instead of a loop, so the pygame scene can drive it one
event at a time and the terminal can drive it with input(). Either way the order is:
the guardian opens the first round (so the player reads a query before writing one), and
the turns then alternate strictly; Ada may scry up to SCRY_PER_TURN times, then casts one query;
the foe perceives, decides, writes its SQL and casts it; then the round ends.
Never imports pygame.

Since sandbox v2 (plan §4.1) the battle also owns the World (magic/world.py): before each of
Ada's casts it snapshots the database, after every cast it asks the World what changed, applies
the reactions' effects (a foe enraged or confused, a refused query undone) and records new
techniques in the Codex. Ada may Rewind to a snapshot; it costs her turn. A world left broken
until the end of the round ends the fight in confusion: no winner, no reward.

STATUS: Fatigue sets Ada's page and faints a spent witch at the end; guardians, turn order, the World (snapshots, Rewind, reactions, tricks), the Codex,
Scrolls, confused foes, the confused ending.
"""

from __future__ import annotations

import copy
import random
from dataclasses import dataclass

from ai.base import CONFUSED_SQL
from ai.roster import GUARDIANS, Guardian
from magic import guard, rules, shelves
from magic.cast import PAGE_ROWS, CastReport, load_state, resolve, sync_state
from magic.db import build_db
from magic.fatigue import Fatigue
from magic.guard import Miscast
from magic.spellbook import Spellbook
from magic.world import Reaction, World
from story.codex import Codex


# The Nested Lich's rules: a measure of her spells, below or above the average of one element's.
RULE_MEASURES = ("mp_cost", "power")
RULE_COMPARES = ("below", "above")
RULE_ELEMENTS = ("Fire", "Frost", "Light", "Shadow", "Storm")
RULES = [(m, c, e) for m, c in (("mp_cost", "below"), ("power", "below"), ("power", "above"))
         for e in RULE_ELEMENTS]


@dataclass
class FoeTurn:
    """What the foe did. The intent is not kept: only the SQL and its result matter."""
    sql: str
    report: CastReport
    reasoning: dict              # brain.explain(), for the F1 overlay
    invitation: str | None       # a technique the foe's book just showed Ada (its Codex page)
    movement: object = None      # the brain's steering order (ai.steering.Movement), if any
    acknowledged: str | None = None   # the foe's technique, which Ada already knew
    confused: bool = False       # the foe could not cast: its book is gone or unreadable
    telegraph: bool = False      # it announced a big spell for its next turn (ai/pressure.py)


@dataclass
class RoundEnd:
    """What happened at the end of a round, for the renderer."""
    turn: int                    # the round that just ended
    mp_gained: dict[str, int]
    winner: str | None
    events: list = None          # what happened at the round's end (allies, minions)


class Battle:
    def __init__(self, seed: int, guardian: str = "slime", brain=None,
                 ada_runes: set[str] | None = None, level: int | None = None,
                 foe_opens: bool = True, codex: Codex | None = None,
                 scrolls: dict[str, str] | None = None, ada_name: str | None = None,
                 fatigue: Fatigue | None = None, inventory: dict[str, int] | None = None,
                 max_rounds: int | None = None, rules_of: dict | None = None,
                 backups: dict | None = None, automaton: dict | None = None,
                 run_log: list[dict] | None = None, tactical: bool = False):
        self.guardian: Guardian = GUARDIANS[guardian]
        g = self.guardian
        # One random generator for the whole battle: same seed, same battle (design doc 5.10).
        self.rng = random.Random(seed)
        self.seed = seed
        self.conn = guard.harden(build_db(level or g.level, foe_ids=[g.foe_id],
                                          inventory=inventory))
        if g.tables:            # its fight's own tables (data/guardians): graves, allies...
            from magic.practice import add_tables
            add_tables(self.conn, g.tables)
            if g.rules.get("time_lock"):
                # The truth, kept in a state he never saw: her Hearth backup (a world backup
                # carries the town's history), or, without one, Esme's almanac.
                name = g.rules["backup_table"] if backups else g.rules["fallback_table"]
                add_tables(self.conn, {name: g.truth or g.tables["clock"]})
                self.truth_table = name
        for name, select in g.views.items():
            self.conn.execute(f'CREATE VIEW "{name}" AS {select}')
        # The Automaton (prompt 09 §3): its saved record (drift rate, corrections), the last
        # draft it wrote, and, in its trial, the task of the round and the progress.
        from magic import automaton as automaton_rules
        self.automaton = automaton if automaton is not None else {
            "drift": automaton_rules.TUNING["trial_rate"], "corrections": 0, "blind": 0,
            "joined": False}
        self.last_draft = None
        self.trial = bool(g.rules.get("trial"))
        self.task_index = self.trial_corrections = self.by_hand = 0
        self.trial_won = False
        self.builds = 0                           # the Architect's successful builds
        self.reshaped = False                     # has the witch reshaped his fortress?
        self.initial_tables = {r[0] for r in self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'")}
        if ada_name:            # the protagonist's name (prompt 06): it lives in the witch row
            self.conn.execute("UPDATE witch SET name = ?", (ada_name,))
        self.state = load_state(self.conn, foe_id=g.foe_id, seed=seed)
        # The Glade assumes nothing beyond SELECT and FROM; each guardian then adds its rune.
        self.state.ada.runes = set(g.ada_runes if ada_runes is None else ada_runes)
        # What she has seen before this fight, plus its lesson: the lesson duel's advice
        # speaks only these words (magic/advisor.vocabulary).
        self.vocabulary = set(self.state.ada.runes) | ({g.signature} - {""})
        self.state.foe.runes = set(g.runes)
        self.state.weakness_locked = g.weakness_locked
        self.fight_rules = dict(g.rules)
        self.state.rules = dict(g.rules)
        if tactical:            # the rematch: the lesson duel's pressure comes back
            self.state.rules["tactical"] = True
            if "tactical_hp" in self.fight_rules:
                self.state.foe.hp = self.state.foe.max_hp = int(self.fight_rules["tactical_hp"])
        self.ada_turns = 0                     # turns Ada has spent (the lesson duel's page)
        self.decisive: str | None = None       # her last query that did something (result card)
        self.recent: list[frozenset] = []      # the spells of her last pages that struck the foe
        self.impatient = False                 # has the guardian lost its patience (said once)?
        self.solved = 0                        # right answers to the guardian's lesson so far
        self.asked: tuple = ()                 # what the guardian asks now (twins, Lich)
        self.asked_solved = 0                  # right answers since it last changed that
        # The Keep's small foes (data/encounters/keep.json) start behind a Ward of Relevance,
        # as Sir Wherewell does once he has cast his: only a filtered, super-effective hit lands.
        if self.fight_rules.get("relevance_ward"):
            self.state.foe.relevance = True
        self.cleared_last = 0                  # clutter rows Ada deleted on her last cast
        self.obeyed = False                    # did her last page reach the Sage in its order?
        self.unordered = 0                     # pages that struck the Sage out of order
        self.joined = False                    # did her last page match the twins' ledgers?
        self.unjoined = 0                      # pages that struck the twins unmatched
        self.renumbered = 0                    # times the twins renumbered the open code
        self.join_cast = False                 # did her last page join the ledgers itself?
        self.deserted = 0                      # soldiers she sent home from the Count's muster
        self.recruited = 0                     # times the Count recruited from his reserves
        self.kept = False                      # did her last page keep the Lich's rule?
        self.strayed = 0                       # pages that struck the Lich outside its rule
        self.rewritten = 0                     # times the Lich rewrote its rule
        self.last_page: list[str] = []         # the spells her last page cast at the Lich
        self.careful = False                   # did she spare every keepsake so far?
        self.chart = rules.load_type_chart(self.conn)
        self.brain = brain if brain is not None else g.make_brain(self.conn)
        # NULL reads the whole run: its lines come from the log, its N-gram learns from it.
        self.run_log = list(run_log or [])
        if hasattr(self.brain, "model"):
            from ai.ngram import signature
            self.brain.model.train(signature(r.get("techniques", [])) for r in self.run_log
                                   if not r.get("miscast"))
        from story.null_lines import lines as null_lines
        self.null_lines = null_lines(self.run_log) if g.key == "null" else []
        self.foe_opens = foe_opens
        self.turn_order: list[str] | None = None
        self.foe_turns = 0
        self.foe_hits: list[int] = []     # HP each foe turn cost Ada (the player saw each one)
        self.winner: str | None = None
        self.queue: list[str] = []
        self.last_round: RoundEnd | None = None
        self.codex = codex if codex is not None else Codex()
        self.spellbook = Spellbook(self.conn, scrolls)
        self.world = World(self.conn, self.state)
        self.rewards: list[dict] = []          # tricks rewarded in this fight
        self.broken_round: int | None = None   # the round the world broke in, if it is broken
        # The run's Fatigue (magic/fatigue.py): it sets the rows of Ada's page and tires with
        # every round and cast. None (tests, the simulator): a rested witch, always 4 rows.
        self.fatigue = fatigue
        self.fainted = False                   # spent: she faints when the fight ends
        self.perceive_summons()
        self.looked: set[str] = set()          # tables Ada has looked at (Insight, once each)
        # A minor encounter (data/encounters): it scatters after max_rounds ("fled": no loss,
        # no reward), and its rules react to the Rule of the Page.
        self.max_rounds = max_rounds
        self.encounter_rules = dict(rules_of or {})
        self._start_round()

    # ------------------------------------------------------------ whose turn

    @property
    def whose_turn(self) -> str:
        """'ada', 'foe' or 'over'."""
        return "over" if self.winner else self.queue[0]

    def _start_round(self) -> None:
        # The order is settled once, in round 1, and then strictly alternates. Re-deciding
        # it every round would let the faster side act twice in a row across the boundary
        # (last in round 1, first in round 2).
        if self.turn_order is None:
            if self.foe_opens:
                first = "foe"      # the guardian teaches by example: its query comes first
            else:
                first = rules.first_mover(self.state, self.rng)
            self.turn_order = [first, "foe" if first == "ada" else "ada"]
        self.queue = list(self.turn_order)
        rules.start_turn(self.state, self.queue[0])

    # ------------------------------------------------------------ a guardian's own rules

    def _count(self, sql: str) -> int:
        try:
            return int(self.conn.execute(sql).fetchone()[0] or 0)
        except Exception:
            return 0

    def perceive_summons(self) -> None:
        """Put what the foe's own tables hold on the state (brains read only the state), and
        the shield its minions give it."""
        if not self.fight_rules:
            return
        if self.trial:
            self.state.summons = {"task": self.task_index, "corrections": self.trial_corrections,
                                  "by_hand": self.by_hand, "drift": self.automaton["drift"]}
            self.state.shield = 0.0          # it cannot be hurt: the trial is won by reading
            return
        if self.fight_rules.get("time_lock"):
            self._perceive_clock()
            return
        if "fortress_shield" in self.fight_rules:
            view = self.fight_rules.get("fortress_view", "fortress")
            rows = self._count(f'SELECT COUNT(*) FROM "{view}"')
            try:
                locked = any("UNIQUE" in (r[0] or "").upper() and "BRICKS" in (r[0] or "").upper()
                             for r in self.conn.execute(
                                 "SELECT sql FROM sqlite_master WHERE type = 'index'"))
            except Exception:
                locked = False
            self.state.summons = {"rows": rows, "locked": locked, "builds": self.builds,
                                  "reshaped": self.reshaped}
            self.state.shield = 1 / (1 + self.fight_rules["fortress_shield"] * rows)
            return
        if "clutter_shield" in self.fight_rules:
            try:
                items = [r[0] for r in self.conn.execute("SELECT item FROM clutter")]
                heap = [dict(zip(("item", "owner", "keepsake", "bulk"), r)) for r in
                        self.conn.execute("SELECT item, owner, keepsake, bulk FROM heap")]
            except Exception:
                items, heap = [], []
            self.state.summons = {"clutter": len(items), "items": items, "heap": heap,
                                  "cleared_last": self.cleared_last, "careful": self.careful}
            self.state.shield = 1 / (1 + self.fight_rules["clutter_shield"] * len(items))
            self.state.foe_power = 1 + self.fight_rules.get("clutter_power", 0) * len(items)
            return
        if "disorder_shield" in self.fight_rules:
            self._perceive_whim()
            return
        if "twin_ward" in self.fight_rules:
            self._perceive_ledgers()
            self._perceive_asked()
            return
        if "banner_shield" in self.fight_rules:
            self._perceive_banners()
            return
        if "lich_ward" in self.fight_rules:
            self._perceive_rule()
            self._perceive_asked()
            return
        if "decree_buff" in self.fight_rules:
            total = self._count("SELECT COUNT(*) FROM decrees")
            wrong = self._count("SELECT COUNT(*) FROM decrees d JOIN archive a "
                                "ON a.subject = d.subject WHERE d.value IS NOT a.value")
            b = self.fight_rules["decree_buff"]
            self.state.summons = {"decrees": total, "wrong": wrong, "corrected": total - wrong}
            self.state.shield = 1 / (1 + b * wrong)
            self.state.foe_power = 1 + b * wrong
            return
        if "relevance_ward" in self.fight_rules:
            return                           # the ward lives on the foe, not in a table
        minions = self._count("SELECT COUNT(*) FROM minions")
        graves = self._count("SELECT COUNT(*) FROM graves WHERE name NOT IN "
                             "(SELECT name FROM minions)")
        self.state.summons = {"minions": minions, "graves_left": graves}
        per = self.fight_rules.get("shield_per_minion", 0)
        self.state.shield = 1 / (1 + per * minions) if per else 1.0

    # ------------------------------------------------------------ the Sorting Sage

    def whim(self) -> str:
        """The order the Sage wants today: the ORDER BY of its last query (its book), or the
        fight's starting whim (an encounter's whim never changes)."""
        r = self.fight_rules
        if r.get("whim_from_book"):
            for sql in reversed(self.state.foe_book):
                found = shelves.order_of(sql)
                if found:
                    return shelves.text(found)
        return r.get("whim", shelves.ANY)

    def _perceive_whim(self) -> None:
        catalogued = shelves.catalogued(self.conn)
        self.state.summons = {"whim": self.whim(), "catalogued": catalogued,
                              "obeyed": self.obeyed, "unordered": self.unordered}
        # At rest the shield is what a page out of order gets; a page in order lifts it for
        # its own cast (ada_cast). A catalogue answers every whim: no shield at all.
        self.state.shield = 1.0 if catalogued else float(self.fight_rules["disorder_shield"])

    def in_order(self, sql: str) -> bool:
        """Would this query reach the Sage sorted its way?"""
        if "disorder_shield" not in self.fight_rules:
            return True
        return shelves.catalogued(self.conn) or shelves.matches(sql, self.whim())

    # ------------------------------------------------------------ the Twin Archivists

    def open_elements(self) -> tuple[str, ...]:
        """What the two ledgers agree on today: una_ledger JOIN ivo_ledger ON the code."""
        try:
            rows = self.conn.execute("SELECT DISTINCT u.element FROM una_ledger u JOIN ivo_ledger "
                                     "i ON i.code = u.code ORDER BY u.element").fetchall()
        except Exception:
            return ()
        return tuple(r[0] for r in rows if isinstance(r[0], str))

    def _perceive_ledgers(self) -> None:
        open_ = self.open_elements()
        self.state.open_elements = open_
        self.state.summons = {"open": list(open_), "joined": self.joined,
                              "join_cast": self.join_cast, "unjoined": self.unjoined,
                              "renumbered": self.renumbered}

    # ------------------------------------------------------------ Count Aggregor

    def companies(self) -> dict[str, int]:
        """How many soldiers each company of the muster has: GROUP BY company, COUNT(*)."""
        try:
            rows = self.conn.execute("SELECT company, COUNT(*) FROM muster GROUP BY company "
                                     "ORDER BY company").fetchall()
        except Exception:
            return {}
        return {c: n for c, n in rows if isinstance(c, str)}

    def _perceive_banners(self) -> None:
        """Every company at quorum or more raises a banner, and each banner shields the Count."""
        quorum = int(self.fight_rules.get("quorum", 3))
        companies = self.companies()
        banners = [c for c, n in companies.items() if n >= quorum]
        try:
            spare = dict(self.conn.execute(
                "SELECT company, COUNT(*) FROM reserves WHERE name NOT IN "
                "(SELECT name FROM muster) GROUP BY company").fetchall())
        except Exception:
            spare = {}
        reserves = sum(spare.values())
        self.state.summons = {"companies": companies, "banners": len(banners),
                              "banner_names": banners,
                              "edge": sum(1 for n in companies.values() if n == quorum),
                              "reserves": reserves, "spare": spare, "quorum": quorum,
                              "deserted": self.deserted,
                              "recruited": self.recruited}
        self.state.shield = 1 / (1 + self.fight_rules["banner_shield"] * len(banners))

    def _banners_changed(self, before: list, report: CastReport) -> None:
        """The banners that fell or rose since before, as lines after the cast."""
        after = self.state.summons.get("banner_names", [])
        for company in before:
            if company not in after:
                report.events.append(("banner_falls", company))
        for company in after:
            if company not in before:
                report.events.append(("banner_rises", company))

    # ------------------------------------------------------------ the Nested Lich

    def lich_rule(self) -> tuple[str, str, str] | None:
        """The Lich's rule (measure, compare, element), or None when it has none (or none that
        makes sense: an unknown measure or comparison is no rule at all)."""
        try:
            row = self.conn.execute("SELECT measure, compare, element FROM lich_rule "
                                    "LIMIT 1").fetchone()
        except Exception:
            return None
        if not row or row[0] not in RULE_MEASURES or row[1] not in RULE_COMPARES:
            return None
        return row[0], row[1], str(row[2])

    def rule_passes(self, rule: tuple[str, str, str]) -> tuple[str, ...]:
        """The names of her spells a rule lets through: a value inside a value."""
        measure, compare, element = rule
        op = "<" if compare == "below" else ">"
        try:
            rows = self.conn.execute(
                f"SELECT name FROM spells WHERE {measure} {op} "
                f"(SELECT AVG({measure}) FROM spells WHERE element = ?)", (element,)).fetchall()
        except Exception:
            return ()
        return tuple(sorted(r[0] for r in rows if isinstance(r[0], str)))

    def _perceive_rule(self) -> None:
        rule = self.lich_rule()
        self.state.open_spells = self.rule_passes(rule) if rule else None
        # What the Lich weighs before rewriting: how many of her last page's spells each rule
        # it could write would let through (fewer is better for it).
        fit = {}
        if self.last_page:
            for candidate in RULES:
                passes = set(self.rule_passes(candidate))
                fit[" ".join(candidate)] = sum(1 for n in self.last_page if n in passes)
        self.state.summons = {"rule": " ".join(rule) if rule else "-",
                              "ruled": rule is not None, "kept": self.kept,
                              "strayed": self.strayed, "rewritten": self.rewritten,
                              "fit": fit}

    def _rule_after(self, report: CastReport) -> None:
        """A page that struck the Lich: did every spell keep its rule?"""
        foe = self.state.foe.name
        hits = [c for c in report.casts if c.kind in ("attack", "area") and c.target == foe]
        if not hits or self.state.open_spells is None:
            return
        self.last_page = [c.spell for c in hits]
        rule = self.state.summons.get("rule", "-")
        self.kept = all(c.spell in self.state.open_spells for c in hits)
        if self.kept:
            report.events.insert(0, ("kept_rule", rule))
        else:
            self.strayed += 1
            report.events.insert(0, ("broke_rule", rule,
                                     round(self.fight_rules["lich_ward"] * 100)))

    def _ledgers_after(self, sql: str, report: CastReport) -> None:
        """A page that struck the twins: did every spell match what the ledgers agree on?"""
        foe = self.state.foe.name
        hits = [c for c in report.casts if c.kind in ("attack", "area") and c.target == foe]
        if not hits:
            return
        upper = sql.upper()
        # A page that joins the ledgers itself follows any renumbering: the twins notice.
        self.join_cast = "JOIN" in upper and "IVO_LEDGER" in upper
        open_ = self.state.open_elements or ()
        self.joined = all(c.element in open_ for c in hits)
        if self.joined:
            report.events.insert(0, ("joined", ", ".join(open_)))
        else:
            self.unjoined += 1
            report.events.insert(0, ("unjoined", ", ".join(open_) or "-",
                                     round(self.fight_rules["twin_ward"] * 100)))

    # ------------------------------------------------------------ the Automaton

    def current_request(self):
        """The trial's task of the round, as a request the witch can ask it to draft."""
        from magic.automaton import Request
        tasks = self.guardian.tasks
        if not tasks:
            return None
        spec = dict(tasks[self.task_index % len(tasks)])
        return Request(**spec)

    def ask(self, request=None):
        """Ask the Automaton for a draft (the trial's task by default). It goes into the editor;
        the next cast is judged against it."""
        from magic import automaton
        request = request or self.current_request()
        if request is None:
            return None
        rate = max(self.automaton["drift"], self.fight_rules.get("doubt_drift", 0.0))
        self.last_draft = automaton.draft(request, self.conn, self.rng, rate)
        self.last_draft.request = request
        return self.last_draft

    def _answers(self, sql: str, conn) -> bool:
        """Does this query return what the round's task asks, on these rows?"""
        from magic.automaton import _ordered, _rows, render
        request = self.current_request()
        if request is None or not sql.lstrip().upper().startswith("SELECT"):
            return False
        asked = render(request)
        ordered = _ordered(asked)                # an asked order is part of the answer
        want = _rows(conn, asked, ordered)
        return want is not None and want == _rows(conn, sql, ordered)

    def _other_rows(self):
        """A copy of the world with other rows in it (the guardian's other_rows): an answer
        that only names today's rows is right by chance, and fails here. None if it has none."""
        import sqlite3
        if not self.guardian.other_rows:
            return None
        copy = sqlite3.connect(":memory:")
        self.conn.backup(copy)
        for sql in self.guardian.other_rows:
            try:
                copy.execute(sql)
            except sqlite3.Error:
                pass                             # she dropped that table: nothing to change
        copy.commit()
        return guard.harden(copy)

    def _automaton_before(self, sql: str) -> dict:
        from magic import automaton
        info = {"verdict": automaton.judge(self.last_draft, sql, self.conn), "task_ok": False,
                "reflected": False, "by_chance": False}
        predicted = getattr(self.brain, "prediction", None)
        if info["verdict"] == "by_hand" and predicted and self.fight_rules.get("reflect_damage"):
            from ai.ngram import signature
            try:
                info["reflected"] = signature(guard.inspect(sql)) == predicted
            except Miscast:
                pass
        if self.trial:
            info["task_ok"] = self._answers(sql, self.conn)
            if info["task_ok"]:
                other = self._other_rows()
                if other is not None and not self._answers(sql, other):
                    info["task_ok"], info["by_chance"] = False, True
        return info

    def _automaton_after(self, info: dict, report: CastReport) -> None:
        from magic import automaton
        verdict, draft = info["verdict"], self.last_draft
        record = self.automaton
        if verdict in ("correction", "blind"):
            record["drift"] = automaton.update_rate(record["drift"], verdict)
            record["corrections" if verdict == "correction" else "blind"] += 1
        if verdict == "blind":
            report.events.append(("drift_cast", draft.slip, draft.note))
        elif verdict == "correction":
            report.events.append(("drift_caught", draft.slip, record["drift"]))
        self.last_draft = None
        if not self.trial:
            return
        if info["by_chance"]:
            report.events.append(("by_chance",))
        if verdict != "by_hand" or info["task_ok"] or info["reflected"]:
            report.ends_turn = True              # an answer to the task is an action, not a look
        r = self.fight_rules
        if info["reflected"]:
            # NULL saw it coming: a typed habit it predicted is turned back on her.
            ada = self.state.ada
            hurt = min(ada.hp, r.get("reflect_damage", 0))
            ada.hp -= hurt
            report.events.append(("reflected", hurt))
            sync_state(self.conn, self.state)
            info["task_ok"] = False
        if info["task_ok"]:
            if verdict == "correction":
                self.trial_corrections += 1
            elif verdict == "by_hand":
                self.by_hand += 1
            self.task_index += 1
            report.events.append(("task_done", verdict, self.trial_corrections, self.by_hand))
        if self.trial_corrections >= r.get("corrections_to_win", 3) or \
                self.by_hand >= r.get("by_hand_to_win", 5):
            self.trial_won = True
            record["joined"] = True
            if self.codex.unlock("AUTOMATON"):
                report.codex.append("AUTOMATON")
            report.events.append(("trial_won", "by_hand" if self.by_hand >= r.get(
                "by_hand_to_win", 5) else "corrections"))
        self.perceive_summons()

    def _perceive_clock(self) -> None:
        truth = getattr(self, "truth_table", None)
        hours = self._count("SELECT COUNT(*) FROM clock")
        wrong = self._count(f'SELECT COUNT(*) FROM "{truth}" t LEFT JOIN clock c ON c.hour = t.hour '
                            "WHERE c.event IS NOT t.event") if truth else hours
        try:
            now = {r[0] for r in self.conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'")}
        except Exception:
            now = set()
        watched = []
        for table in sorted(now - self.initial_tables):
            try:
                cols = {r[1] for r in self.conn.execute(f'PRAGMA table_info("{table}")')}
            except Exception:
                continue
            if {"hour", "event"} <= cols:
                watched.append(table)            # a copy she made in the fight: he saw it
        self.state.summons = {"wrong": wrong, "hours": max(hours, 8), "watched": watched}
        self.state.shield = 0.0 if wrong else 1.0     # out of time's reach while the clock lies

    def _paradox(self, before_wrong: int, report: CastReport, power: float = 1.0) -> None:
        """Her cast left the clock exactly as the backup says: the paradox strikes him."""
        r = self.fight_rules
        if not r.get("time_lock") or before_wrong == 0 or self.state.summons.get("wrong", 1):
            return
        ada, foe = self.state.ada, self.state.foe
        if ada.mp < r.get("paradox_mp", 0):
            report.events.append(("paradox_weak",))
            return
        ada.mp -= r.get("paradox_mp", 0)
        damage = min(foe.hp, round(foe.max_hp * r.get("paradox_damage", 0.25) * power))
        foe.hp -= damage
        report.events.append(("paradox", foe.name, damage))
        if not foe.alive:
            report.events.append(("faint", foe.name))
        sync_state(self.conn, self.state)

    def _round_hooks(self) -> list[tuple]:
        """The end of a round in a fight with summons: allies banish minions (or strike),
        minions strike the witch. Real rows decide it: the minions table, the summoned allies."""
        events: list[tuple] = []
        r = self.fight_rules
        if not r:
            return events
        state = self.state
        # The risen strike first (they climb out swinging); then the allies answer.
        if r.get("minions_strike"):
            try:
                minions = self.conn.execute("SELECT name, power, element FROM minions").fetchall()
            except Exception:
                minions = []
            for name, power, element in minions:
                if not state.ada.alive or not isinstance(power, int):
                    continue
                hit = rules.damage(max(0, power), element, state.ada, self.chart, self.rng)
                rules.apply_hit(state.ada, hit)
                events.append(("minion_strikes", name, hit.amount))
        if r.get("allies_fight"):
            for ally in state.allies:
                try:
                    weakest = self.conn.execute(
                        "SELECT rowid, name FROM minions ORDER BY power, rowid LIMIT 1").fetchone()
                except Exception:
                    weakest = None
                if weakest:
                    self.conn.execute("DELETE FROM minions WHERE rowid = ?", (weakest[0],))
                    events.append(("ally_banishes", ally["name"], weakest[1]))
                elif state.foe.alive:
                    hit = rules.damage(ally["power"], ally["element"], state.foe, self.chart,
                                       self.rng)
                    rules.apply_hit(state.foe, hit)
                    events.append(("ally_strikes", ally["name"], hit.amount))
        self.perceive_summons()
        sync_state(self.conn, self.state)
        return events

    def page_rows(self) -> int:
        """The rows Ada's page shows right now (her Fatigue band, plus Focus). In the Slime's
        lesson duel the page changes every turn (data/duels.json page_cycle), never above
        what her Fatigue allows."""
        rows = self.fatigue.page_rows() if self.fatigue is not None else PAGE_ROWS
        cycle = self.fight_rules.get("page_cycle")
        if cycle:
            rows = min(rows, cycle[self.ada_turns % len(cycle)])
        return rows

    def page_spells(self, sql: str) -> frozenset:
        """The spells a read query would put on the page (nothing is cast)."""
        try:
            if guard.inspect(sql).kind != "read":
                return frozenset()
            with guard.sandbox(self.conn):
                rows = self.conn.execute(sql).fetchmany(self.page_rows())
            known = {r[0] for r in self.conn.execute(
                "SELECT name FROM spells WHERE kind IN ('attack', 'area')")}
        except Exception:
            return frozenset()
        return frozenset(v for row in rows for v in row if isinstance(v, str) and v in known)

    def read_page(self, spells) -> bool:
        """Did her last repeat_after pages that struck it cast exactly these spells?"""
        n, spells = int(VARIETY["repeat_after"]), frozenset(spells)
        return bool(spells) and self.guardian.key in VARIETY["guardians"] and \
            len(self.recent) >= n and all(page == spells for page in self.recent)

    def read_before(self, sql: str) -> int:
        """When her last repeat_after pages cast these same spells, the guardian has read the
        page and braces for it (data/variety.json): how many times; else 0. What the page
        casts counts, not how it is written: one more column does not make it new."""
        return int(VARIETY["repeat_after"]) if self.read_page(self.page_spells(sql)) else 0

    def idea_power(self) -> float:
        """How much harder an idea understood hits (data/variety.json, idea): after
        repeat_after right answers each one more adds a step, so a fight she has understood
        ends instead of asking for the same query again and again."""
        idea = VARIETY["idea"]
        if self.guardian.key not in VARIETY["guardians"]:
            return 1.0
        extra = max(0, self.solved - int(VARIETY["repeat_after"]) + 1)
        return min(float(idea["max"]), 1.0 + float(idea["step"]) * extra)

    def impatience(self) -> float:
        """A guardian loses patience: after patience.rounds rounds its spells hit a step harder
        each round (data/variety.json), so a fight is decided by ideas, not by healing on."""
        if self.guardian.key not in VARIETY["guardians"]:
            return 1.0
        late = max(0, self.state.turn - int(VARIETY["patience"]["rounds"]))
        return 1.0 + float(VARIETY["patience"]["step"]) * late

    def _idea_after(self, report: CastReport, braced: int, power: float) -> None:
        """Was this cast a right answer to the lesson? A page the guardian had read is not."""
        kinds = VARIETY["solves"].get(self.guardian.key, ())
        right = any(e[0] in kinds or (e[0] == "write_effect" and e[2] in kinds)
                    for e in report.events) or (report.ends_turn and report.kind in kinds)
        if not right or braced:
            return
        self.solved += 1
        self.asked_solved += 1
        after = self.idea_power()
        if after > power:
            report.events.append(("idea", round((after - 1) * 100)))

    def _perceive_asked(self) -> None:
        """What the guardian asks now; after repeat_after right answers its question is stale
        and the brain changes it (the twins renumber, the Lich rewrites its rule)."""
        s = self.state
        asked = (s.open_elements, s.open_spells)
        if asked != self.asked:
            self.asked, self.asked_solved = asked, 0
        s.summons["stale"] = self.asked_solved >= int(VARIETY["repeat_after"])

    def lesson_shield(self, sql: str) -> float | None:
        """The Slime's lesson shield for this query, or None outside its duel: full damage
        when the page is filled exactly, as many rows as it holds (data/duels.json)."""
        share = self.fight_rules.get("fit_shield")
        if share is None:
            return None
        try:
            runes = guard.inspect(sql)
        except Miscast:
            return None
        if runes.kind != "read":
            return float(share)
        try:
            with guard.sandbox(self.conn):
                count = len(self.conn.execute(sql).fetchall())
        except Exception:
            return float(share)
        return 1.0 if count == self.page_rows() else float(share)

    def _over(self) -> None:
        """The fight just ended (any outcome). A spent witch faints now (prompt 08)."""
        if self.fatigue is not None and self.fatigue.faints:
            self.fainted = True

    def _advance(self) -> None:
        """The current side is done: check for a winner, then pass the turn or end the round."""
        self.winner = rules.winner(self.state) or ("ada" if self.trial_won else None)
        if self.winner:
            self._over()
            return
        self.queue.pop(0)
        if self.queue:
            rules.start_turn(self.state, self.queue[0])
            return
        before = {"ada": self.state.ada.mp, "foe": self.state.foe.mp}
        turn = self.state.turn
        # A world that stays broken (the foe deleted, never rewound) cannot host a fight. Ada
        # always gets one more turn to rewind; if the world is still broken at the end of the
        # next round, the fight dissolves in confusion and the Codex suggests backups.
        if self.state.ending == "confused" or self.state.integrity == "broken":
            if self.broken_round is None:
                self.broken_round = turn
            elif turn > self.broken_round:
                self.winner = "confused"
                self.codex.unlock("backups")
                self.last_round = RoundEnd(turn, {"ada": 0, "foe": 0}, self.winner)
                self._over()
                return
        else:
            self.broken_round = None
        hooks = self._round_hooks()
        self.winner = rules.winner(self.state) or rules.end_of_round(self.state)
        if not self.winner and self.max_rounds and turn >= self.max_rounds:
            self.winner = "fled"                       # the swarm scatters: nobody lost
        gained = {"ada": self.state.ada.mp - before["ada"],
                  "foe": self.state.foe.mp - before["foe"]}
        self.last_round = RoundEnd(turn, gained, self.winner, hooks)
        if self.fatigue is not None:
            self.fatigue.rise("round")
        sync_state(self.conn, self.state)      # the regenerated MP must be visible to queries
        if self.winner:
            self._over()
        else:
            self._start_round()

    # ------------------------------------------------------------ the two sides

    def explain(self, sql: str) -> tuple[list[str], int]:
        """The query plan SQLite chose (SCAN, SEARCH ... USING INDEX) and how many rows the
        scanned tables hold: the statistics screen shows rows scanned against rows returned.
        Only for a read; it runs nothing (EXPLAIN never touches the data)."""
        try:
            plan = [row[3] for row in self.conn.execute(f"EXPLAIN QUERY PLAN {sql}")]
        except Exception:
            return [], 0
        scanned = 0
        for step in plan:
            words = step.split()
            if len(words) >= 2 and words[0] == "SCAN" and words[1].isidentifier():
                try:
                    scanned += self.conn.execute(f'SELECT COUNT(*) FROM "{words[1]}"').fetchone()[0]
                except Exception:
                    pass
        return plan, scanned

    def ada_cast(self, sql: str) -> CastReport:
        """Ada's query. Raises guard.Miscast for a rejected query; in Apprentice mode a miscast
        is free, so her turn simply continues. A scry does not end the turn either."""
        if self.whose_turn != "ada":
            raise RuntimeError(f"It is not Ada's turn ({self.whose_turn}).")
        self.last_round = None
        snap = self.world.snapshot(self.state)                 # the way back, taken first
        self.perceive_summons()
        wrong_before = self.state.summons.get("wrong", 0)
        banners_before = list(self.state.summons.get("banner_names", []))
        drafted = self._automaton_before(sql) if (self.trial or self.last_draft) else None
        lesson = self.lesson_shield(sql)
        if lesson is not None:
            self.state.shield = lesson                         # the lesson decides the hit
        shield_before = self.state.shield
        sorted_ = None
        if "disorder_shield" in self.fight_rules:
            whim = self.whim()
            sorted_ = self.in_order(sql)
            if sorted_:
                self.state.shield = 1.0                        # read in its order: full power
        power = self.idea_power()
        self.state.shield *= power                             # an idea understood hits harder
        read_before = self.read_before(sql)
        if read_before:
            self.state.shield *= float(VARIETY["share"])       # it has read this page already
        try:
            report = resolve(self.conn, self.state, sql, "ada", self.rng, self.chart,
                             page_rows=self.page_rows())
        except Miscast:
            self.state.shield = shield_before
            self.world.discard(snap)                           # nothing happened
            if self.fatigue is not None:
                self.fatigue.note(None)                        # a miscast breaks Focus
            raise
        found = self.world.assess("player", report.statements, report.outcome, report)
        if found.refusal is not None or found.duplicate:
            # The world refuses this one (the witch's own row, a name used twice): undo it all.
            self.state = self._restore(snap)
            self.world.discard(snap)
            if found.duplicate:
                raise Miscast("miscast.duplicate_name", name=found.duplicate)
            raise Miscast(found.refusal.line_key)
        self._apply(found, report)
        self.state.shield = shield_before
        if read_before:
            report.events.append(("read_before", read_before))
        if report.casts or any(e[0] in ("write_effect", "task_done", "trial_won", "banner_falls",
                                        "drift_caught") for e in report.events):
            self.decisive = sql                                # her last query that did something
        if lesson is not None:
            report.lesson = lesson
            self.state.shield = 1.0
        if report.ends_turn and report.kind != "miscast":
            self.ada_turns += 1
        if sorted_ is not None:
            self._whim_after(sorted_, whim, report)
        if "twin_ward" in self.fight_rules:
            self._ledgers_after(sql, report)
        if "lich_ward" in self.fight_rules:
            self._rule_after(report)
        for technique in sorted(report.runes):                 # the Codex remembers
            if self.codex.record(technique, sql, self.state.turn):
                report.codex.append(technique)
            self.state.ada.runes.add(technique)
        self.spellbook.note(sql, bool(report.casts))
        struck = frozenset(c.spell for c in report.casts if c.kind in ("attack", "area")
                           and c.target == self.state.foe.name)
        if struck:
            self.recent = (self.recent + [struck])[-int(VARIETY["repeat_after"]):]
        if drafted is not None:
            self._automaton_after(drafted, report)
        if self.fight_rules.get("time_lock"):
            self.perceive_summons()
            self._paradox(wrong_before, report, power)
        if "fortress_shield" in self.fight_rules and report.kind in ("schema", "transaction"):
            self.reshaped = True
        if "clutter_shield" in self.fight_rules:
            cleared = [e for e in report.events if e[0] == "write_effect" and e[2] == "clear"]
            self.cleared_last = len(cleared)
            if cleared:
                self.careful = not any(e[4].get("keepsake") for e in cleared)
        self.perceive_summons()
        if "banner_shield" in self.fight_rules:
            self.deserted += sum(1 for e in report.events
                                 if e[0] == "write_effect" and e[2] == "desert")
            self.state.summons["deserted"] = self.deserted
            self._banners_changed(banners_before, report)
        self._idea_after(report, read_before, power)
        if report.overflow and self.encounter_rules:
            self._overflow_rules(report)
        if report.scry:
            self._insight(report)
        if self.fatigue is not None:
            self.fatigue.rise("cast")
            self.fatigue.note(report)
        if report.scry and not report.ends_turn and not found.changes:
            self.world.discard(snap)                           # a free look changes nothing
        else:
            snap.summary_key, snap.summary_args = _summary(report)
        self.state.ada_casts.append(self._remember(report))   # what the foe can perceive
        if report.ends_turn:
            self._advance()
        return report

    def _whim_after(self, sorted_: bool, whim: str, report: CastReport) -> None:
        """A page that struck the Sage: was it in its order? The line comes before the hits."""
        foe = self.state.foe.name
        if not any(c.kind in ("attack", "area") and c.target == foe for c in report.casts):
            return
        self.obeyed = sorted_
        if sorted_:
            report.events.insert(0, ("in_order", whim))
        else:
            self.unordered += 1
            report.events.insert(0, ("out_of_order", whim,
                                     round(self.fight_rules["disorder_shield"] * 100)))

    def _insight(self, report: CastReport) -> None:
        """Discovery (prompt 08 §3): the first free look at each table in a battle pays a
        little MP, and the first one of all opens the Codex page about exploring the data."""
        from magic.tutorial import tables_read
        try:
            tables = tables_read(report.sql)
        except Exception:
            return
        new = sorted(t for t in tables if t not in self.looked and t in INSIGHT_TABLES)
        if not new:
            return
        self.looked.update(new)
        gained = rules.restore_mp(self.state.ada, INSIGHT["mp"] * len(new))
        report.insight = new
        report.events.append(("insight", tuple(new), gained))
        sync_state(self.conn, self.state)
        if self.codex.unlock(INSIGHT["codex"]):
            report.codex.append(INSIGHT["codex"])

    def _overflow_rules(self, report: CastReport) -> None:
        """A minor encounter's lesson about the page: what spills off it feeds the foe or
        hurts the witch (data/encounters/*.json, rules)."""
        lost = report.overflow
        if self.encounter_rules.get("overflow_heals") and self.state.foe.alive:
            healed = rules.heal(self.state.foe, lost * self.encounter_rules["overflow_heals"])
            report.events.append(("overflow_heals", self.state.foe.name, healed))
        if self.encounter_rules.get("overflow_hurts"):
            ada = self.state.ada
            hurt = min(ada.hp, lost * self.encounter_rules["overflow_hurts"])
            ada.hp -= hurt
            report.events.append(("overflow_hurts", ada.name, hurt))
        sync_state(self.conn, self.state)

    def inventory(self) -> dict[str, int]:
        """The satchel as it stands now (the save keeps it after the battle)."""
        try:
            rows = self.conn.execute("SELECT name, qty FROM items").fetchall()
        except Exception:
            return {}
        out: dict[str, int] = {}
        for name, qty in rows:
            if isinstance(name, str) and isinstance(qty, int) and qty > 0:
                out[name] = out.get(name, 0) + qty
        return out

    # ------------------------------------------------------------ the world's consequences

    def _restore(self, snap) -> rules.BattleState:
        state = self.world.restore(snap)
        self.world.state = state
        sync_state(self.conn, state)
        return state

    def _apply(self, found, report: CastReport) -> None:
        """Turn the World's reactions into effects, and record them on the report."""
        state = self.state
        state.integrity, state.missing = found.integrity, found.missing
        for reaction in found.reactions:
            match reaction.effect:
                case "foe_rages":
                    state.foe_rage = True
                case "foe_forgets":
                    state.foe_forgets = True
                case "fight_ends_confused":
                    state.ending = "confused"
                case "forget_chart":
                    self.chart = {}                            # every element hits normally
                case "codex_unlock":
                    if reaction.page and self.codex.unlock(reaction.page):
                        report.codex.append(reaction.page)
        for trick in found.tricks:
            reward = dict(trick["reward"], trick=trick["id"])
            self.rewards.append(reward)
            if reward.get("codex") and self.codex.unlock(reward["codex"]):
                report.codex.append(reward["codex"])
            report.tricks.append(Reaction(trick["id"], trick["speaker"], trick["line_key"],
                                          "none"))
        report.reactions = list(found.reactions)
        report.integrity = found.integrity

    def rewind(self, index: int) -> CastReport:
        """Turn the world back to snapshot `index`: the database and the battle state. It costs
        Ada's turn, it is written in query_log, and the guardian comments on it."""
        if self.whose_turn != "ada":
            raise RuntimeError(f"It is not Ada's turn ({self.whose_turn}).")
        free = self.state.free_rewinds > 0                     # an Hourglass Charm was used
        snap, state = self.world.rewind(index)
        state.scries_used = 0
        self.broken_round = None
        self.state = state
        self.world.state = state
        self.spellbook.ensure_views()                          # Scrolls outlive time travel
        sync_state(self.conn, state)
        try:
            self.conn.execute("INSERT INTO query_log (turn, caster, sql, clauses, rows_out, "
                              "rows_cast, seed) VALUES (?, ?, ?, 'REWIND', 0, 0, ?)",
                              (state.turn, state.ada.name, f"-- REWIND to turn {snap.turn}",
                               state.rng_seed))
        except Exception:
            pass
        found = self.world.assess("player", extra=("rewind",))
        report = CastReport(sql=f"-- REWIND to turn {snap.turn}", caster="ada", columns=[],
                            rows=[], visible=0, visible_columns=[], runes=frozenset(),
                            mp_before=state.ada.mp, kind="rewind")
        report.events.append(("rewind", snap.turn))
        self._apply(found, report)
        self.last_round = None
        if free:
            report.ends_turn = False                           # the charm pays for it
            report.events.append(("free_rewind",))
        else:
            self._advance()
        return report

    def _remember(self, report: CastReport) -> rules.CastMemory:
        foe = self.state.foe.name
        hits = [c for c in report.casts if c.kind in ("attack", "area") and c.target == foe]
        return rules.CastMemory(
            turn=self.state.turn, runes=tuple(sorted(report.runes)),
            elements=tuple(c.element for c in report.casts if c.element),
            damage=sum(c.damage for c in hits),
            super_effective=any(c.effective >= rules.SUPER_EFFECTIVE for c in hits),
            overflow=report.overflow, scry=report.scry)

    def foe_act(self) -> FoeTurn:
        """The foe's five-stage loop (design doc 5.1): perceive, decide, express, execute, reveal."""
        if self.whose_turn != "foe":
            raise RuntimeError(f"It is not the foe's turn ({self.whose_turn}).")
        self.last_round = None
        self.foe_turns += 1
        self.perceive_summons()
        banners_before = list(self.state.summons.get("banner_names", []))
        hp_before = self.state.ada.hp
        snapshot = copy.deepcopy(self.state)                  # perceive: a copy it cannot change
        intent = self.brain.decide(snapshot, self.rng)        # decide
        reasoning = self.brain.explain()
        telegraph = bool(getattr(self.brain, "telegraphed", False))
        movement = getattr(self.brain, "movement", None)
        if intent.kind == "confused":                         # express
            sql = CONFUSED_SQL
        else:
            sql = self.guardian.style(intent, self.state, self.foe_turns)
        del intent                                            # from here on only the SQL counts
        confused = False
        calm, patience = self.state.foe_power, self.impatience()
        self.state.foe_power = calm * patience
        try:
            report = resolve(self.conn, self.state, sql, "foe", self.rng, self.chart)  # execute
        except Miscast:
            # Its book is gone or reshaped: it stares at an empty page, and its turn is spent.
            confused = True
            self.state.foe_book.append(sql)
            report = CastReport(sql=sql, caster="foe", columns=[], rows=[], visible=0,
                                visible_columns=[], runes=frozenset(), mp_before=self.state.foe.mp,
                                scry=True, kind="read")
            report.events.append(("confused", self.state.foe.name))
            if "fortress_shield" in self.fight_rules and "INSERT INTO bricks" in sql and \
                    self.state.summons.get("locked"):
                report.events.append(("tripped", self.state.foe.name))   # her UNIQUE rule
        self.state.foe_power = calm
        if patience > 1 and not self.impatient:
            self.impatient = True
            report.events.insert(0, ("impatient", self.state.foe.name))
        if "twin_ward" in self.fight_rules and not confused and "UPDATE ivo_ledger" in sql:
            self.renumbered += 1
        if "fortress_shield" in self.fight_rules and not confused and \
                report.kind == "transaction" and "INSERT INTO bricks" in sql:
            self.builds += 1
        if "lich_ward" in self.fight_rules and not confused and "UPDATE lich_rule" in sql:
            self.rewritten += 1
        if "banner_shield" in self.fight_rules and not confused and "INSERT INTO muster" in sql:
            self.recruited += 1
        self.perceive_summons()
        if "banner_shield" in self.fight_rules:
            self._banners_changed(banners_before, report)
        found = self.world.assess("foe", report=report)
        self._apply(found, report)
        self.foe_hits.append(max(0, hp_before - self.state.ada.hp))
        invitation, acknowledged = self._invitation(report)   # reveal
        self._advance()
        return FoeTurn(sql, report, reasoning, invitation, movement, acknowledged, confused,
                       telegraph)

    def _invitation(self, report: CastReport) -> tuple[str | None, str | None]:
        """The foe's book shows its signature technique (design doc 3.6). If Ada has not used it
        yet, the Codex records the demonstration (taught); if she has, it is acknowledged."""
        rune = self.guardian.signature
        if not rune or rune not in report.runes:
            return None, None
        if rune in self.state.ada.runes:
            return None, rune
        self.state.ada.runes.add(rune)
        if self.codex.demonstrate(rune, report.sql, self.guardian.key, self.state.turn):
            report.codex.append(rune)
        return rune, None


def _exploration() -> dict:
    import json
    from magic.db import DATA_DIR
    with open(DATA_DIR / "exploration.json", encoding="utf-8") as f:
        return json.load(f)


EXPLORATION = _exploration()
INSIGHT = EXPLORATION["insight"]
INSIGHT_TABLES = set(INSIGHT["tables"])


def _variety() -> dict:
    import json
    from magic.db import DATA_DIR
    with open(DATA_DIR / "variety.json", encoding="utf-8") as f:
        return json.load(f)


VARIETY = _variety()


def earned_satchel(guardian: str) -> dict[str, int]:
    """What a player carries into a guardian's fight on a first attempt: the starting satchel
    (data/items.csv) plus what every earlier guardian dropped (data/exploration.json)."""
    from ai.roster import ORDER
    from magic.db import DATA_DIR, read_csv
    satchel = {r["name"]: r["qty"] for r in read_csv(DATA_DIR / "items.csv") if r["qty"]}
    for key in ORDER[:ORDER.index(guardian)] if guardian in ORDER else []:
        for name, qty in EXPLORATION["drops"].get(key, {}).items():
            satchel[name] = satchel.get(name, 0) + qty
    return satchel


def _summary(report: CastReport) -> tuple[str, dict]:
    """One line for the Rewind page: what the cast after this snapshot did."""
    for statement in report.statements:
        if statement.kind in ("write", "schema") and statement.target:
            return f"world.summary.{statement.verb}", {"table": statement.target}
    if report.kind == "transaction":
        return "world.summary.transaction", {}
    if report.casts:
        return "world.summary.cast", {}
    return "world.summary.read", {}
