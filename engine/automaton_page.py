"""The Grimoire's "ask the Automaton" page (prompt 09 §3): pick a request, get a draft to edit.

How it works: in the Automaton's trial (F9) the page drafts the round's task straight away. Once
the Automaton has joined the party, F9 in any fight opens a small structured menu: the shape
(filter, sort, join, aggregate, write), the table, the column, a value from that column's real
values, a limit; ENTER asks for the draft. The draft goes into the editor *for editing*:
casting it unedited is allowed, and the battle judges the cast against the draft
(magic/automaton.py: a correction lowers the drift; blind trust raises it). The drift rate is
always on show. A free-text request is deliberately not offered (the menu keeps it honest).

Must not: no rules here; no literal player-visible text; nothing is cast from this page.

STATUS: trial task drafting, the structured menu, the drift readout, request descriptions.
"""

from __future__ import annotations

import pygame

from engine import render
from engine.grimoire import wrap
from engine.textinput import layout
from i18n import t
from magic.automaton import MENU, Request

ROWS = ("shape", "table", "column", "value", "limit")


def describe(request: Request) -> str:
    """A request in words (i18n): what the witch asked for, to read the draft against."""
    parts = {"table": request.table, "column": request.column or "-",
             "value": "-" if request.value is None else repr("") if request.value == "" else
             str(request.value),
             "op": request.op, "order": request.order, "select": ", ".join(request.select),
             "limit": request.limit or "-", "fallback": request.fallback or "-"}
    if request.shape == "join" and request.join:
        parts.update(other=request.join["table"], on=" = ".join(request.join["on"]),
                     jcolumn=request.join["column"], jop=request.join.get("op", "="),
                     jvalue=request.join["value"])
    key = "reveal_all" if request.shape == "reveal" and request.value is None else request.shape
    return t(f"automaton.request.{key}", **parts)


class AutomatonPage:
    def __init__(self, scene):
        self.scene = scene
        battle = scene.battle
        tables = [r[0] for r in battle.conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT IN "
            "('query_log', 'relics') ORDER BY name")]
        self.tables = tables or ["spells"]
        self.choice = {"shape": "filter", "table": "spells" if "spells" in tables else tables[0],
                       "column": None, "value": None, "limit": None}
        self.row = 0
        self._fit()

    def columns(self) -> list[str]:
        return [r[1] for r in self.scene.battle.conn.execute(
            f'PRAGMA table_info("{self.choice["table"]}")')]

    def values(self) -> list:
        col = self.choice["column"]
        try:
            return [r[0] for r in self.scene.battle.conn.execute(
                f'SELECT DISTINCT "{col}" FROM "{self.choice["table"]}" LIMIT 8')]
        except Exception:
            return []

    def _fit(self) -> None:
        cols = self.columns()
        if self.choice["column"] not in cols:
            self.choice["column"] = next((c for c in ("element", "kind", "name") if c in cols),
                                         cols[0] if cols else None)
        vals = self.values()
        if self.choice["value"] not in vals:
            self.choice["value"] = vals[0] if vals else None

    def request(self) -> Request:
        c = self.choice
        select = ["name"] if "name" in self.columns() else [self.columns()[0]]
        if c["shape"] == "sort":
            return Request("sort", c["table"], c["column"], order="ASC", limit=c["limit"] or 3,
                           select=select)
        if c["shape"] == "missing":
            return Request("missing", c["table"], c["column"], select=select)
        if c["shape"] == "aggregate":
            return Request("aggregate", c["table"], c["column"])
        if c["shape"] == "join" and c["table"] == "spells":
            return Request("join", "spells", select=["name"], limit=c["limit"] or 4,
                           join={"table": "type_chart", "on": ["element", "attack"],
                                 "column": "defend", "op": "=",
                                 "value": self.scene.battle.state.foe.element or "Arcane"})
        if c["shape"] == "write" and "villagers" in self.tables and "allies" in self.tables:
            return Request("write", "allies", "power", 0, ">", limit=c["limit"] or 2,
                           select=["name", "power", "element"], source="villagers")
        return Request("filter", c["table"], c["column"], c["value"], "=", limit=c["limit"],
                       select=select)

    def ask(self, request: Request | None = None) -> None:
        battle = self.scene.battle
        draft = battle.ask(request)
        if draft is None:
            return
        self.scene.editor.set_text(layout(draft.sql, self.scene.editor.columns))
        self.scene.automaton_line = describe(draft.request)
        self.scene.game.audio.play("rune")

    def handle(self, event) -> bool:
        """True while the page stays open."""
        if event.type != pygame.KEYDOWN:
            return True
        if event.key == pygame.K_ESCAPE:
            return False
        if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.ask(self.request())
            return False
        if event.key == pygame.K_UP:
            self.row = (self.row - 1) % len(ROWS)
        elif event.key == pygame.K_DOWN:
            self.row = (self.row + 1) % len(ROWS)
        elif event.key in (pygame.K_LEFT, pygame.K_RIGHT):
            step = 1 if event.key == pygame.K_RIGHT else -1
            name = ROWS[self.row]
            options = {"shape": list(MENU), "table": self.tables, "column": self.columns(),
                       "value": self.values(), "limit": [None, 1, 2, 3, 4]}[name]
            if options:
                i = options.index(self.choice[name]) if self.choice[name] in options else 0
                self.choice[name] = options[(i + step) % len(options)]
                self._fit()
        return True

    def draw(self, canvas) -> None:
        f = render.font()
        box = pygame.Rect(150, 6, 166, 62)
        render.panel(canvas, box)
        f.draw(canvas, t("automaton.page_title"), (box.x + 4, box.y + 3), render.VIOLET)
        for i, name in enumerate(ROWS):
            y = box.y + 13 + i * 8
            value = self.choice[name]
            label = f"{t('automaton.row.' + name)}: {'-' if value is None else value}"
            if i == self.row:
                f.draw(canvas, ">", (box.x + 3, y), render.GOLD)
            f.draw(canvas, label, (box.x + 9, y), render.INK if i == self.row else render.SLATE)
        f.draw(canvas, t("automaton.page_keys"), (box.x + 4, box.bottom - 9), render.SLATE)


def drift_label(battle) -> str:
    return t("automaton.drift", rate=round(battle.automaton["drift"] * 100))
