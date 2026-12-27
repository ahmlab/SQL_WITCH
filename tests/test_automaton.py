"""The Automaton (prompt 09 §3): a drifting generator, its trial, the ally page."""

import random
from collections import Counter

import pytest

from magic import automaton, guard
from magic.automaton import SHAPES, SLIPS, Request, draft, judge, update_rate
from magic.battle import Battle
from magic.db import build_db
from magic.practice import add_tables
from ai.roster import GUARDIANS
from sim.bots import Bot, competent, play, win_rate

REQUESTS = [
    Request("filter", "spells", "element", "Storm", "=", limit=3, select=["name", "mp_cost"]),
    Request("filter", "spells", "power", 50, ">=", limit=4, select=["name", "power"]),
    Request("sort", "spells", "mp_cost", order="ASC", limit=2, select=["name", "mp_cost"]),
    Request("aggregate", "spells", "element"),
    Request("join", "spells", select=["name"], limit=4,
            join={"table": "type_chart", "on": ["element", "attack"], "column": "multiplier",
                  "op": ">", "value": 1}),
    Request("write", "allies", "power", 0, ">", limit=2, select=["name", "power", "element"],
            source="villagers"),
]


def world():
    conn = guard.harden(build_db(level=5, foe_ids=[20]))
    add_tables(conn, GUARDIANS["gravedigger"].tables)
    return conn


def test_every_shape_drafts_syntactically_perfect_sql_and_never_forbidden_sql():
    conn = world()
    add_tables(conn, GUARDIANS["null"].tables)
    shapes = set()
    for r in REQUESTS + [Request("reveal", "sea", "value", 2, select=["id", "value"],
                                 fallback="echo"),
                         Request("missing", "sea", "value", select=["id"])]:
        shapes.add(r.shape)
        for seed in range(30):
            d = draft(r, conn, random.Random(seed), 1.0)
            guard.inspect(d.sql)                          # raises Miscast for forbidden SQL
            if d.sql.startswith("SELECT"):
                conn.execute(d.sql).fetchall()            # and it runs
    assert shapes == set(SHAPES)


def test_drift_rate_and_kinds_are_as_configured():
    conn = world()
    r = REQUESTS[1]
    slips = Counter()
    n = 400
    for seed in range(n):
        d = draft(r, conn, random.Random(seed), 0.5)
        slips[d.slip] += 1
    expected = 0.5 * (1 - automaton.TUNING["specificity_discount"] * r.specificity)
    assert abs((n - slips[None]) / n - expected) < 0.07
    assert set(slips) - {None} <= set(SLIPS)
    kinds = {draft(REQUESTS[4], conn, random.Random(s), 1.0).slip for s in range(80)}
    assert "missing_join" in kinds and "off_by_one" in kinds


def test_every_slip_is_one_readable_change():
    conn = world()
    for r in REQUESTS[:3]:
        for seed in range(20):
            d = draft(r, conn, random.Random(seed), 1.0)
            if d.slip:
                assert d.sql != d.intended and d.note["asked"] != d.note["wrote"]


def test_a_complete_request_drifts_less():
    vague = Request("filter", "spells", "element", "Storm")
    full = Request("filter", "spells", "element", "Storm", limit=3, select=["name", "mp_cost"])
    assert full.specificity > vague.specificity


def test_judge_tells_a_correction_from_blind_trust():
    conn = world()
    d = next(d for seed in range(50)
             if (d := draft(REQUESTS[0], conn, random.Random(seed), 1.0)).slip)
    assert judge(d, d.sql, conn) == "blind"
    assert judge(d, d.intended, conn) == "correction"
    assert judge(None, d.intended, conn) == "by_hand"


def test_corrections_lower_the_rate_and_blind_casts_raise_it():
    t = automaton.TUNING
    assert update_rate(0.6, "correction") == pytest.approx(0.6 - t["correction_step"])
    assert update_rate(0.6, "blind") == pytest.approx(0.6 + t["blind_step"])
    assert update_rate(t["min_rate"], "correction") == t["min_rate"]


def test_an_unedited_draft_casts_through_the_real_pipeline():
    b = Battle(seed=3, guardian="automaton", foe_opens=False)
    d = b.ask()
    report = b.ada_cast(d.sql)
    assert report.sql == d.sql and b.conn.execute(
        "SELECT COUNT(*) FROM query_log WHERE sql = ?", (d.sql,)).fetchone()[0] == 1


def test_the_trial_is_won_by_three_corrections_and_it_joins():
    b = Battle(seed=4, guardian="automaton", foe_opens=False)
    for _ in range(60):
        if b.whose_turn == "over":
            break
        if b.whose_turn == "foe":
            b.foe_act()
            continue
        d = b.ask()
        b.ada_cast(d.intended if d.slip else d.sql)
    assert b.winner == "ada" and b.trial_corrections >= 3
    assert b.automaton["joined"] and b.codex.knows("AUTOMATON")


def test_damage_never_wins_the_trial():
    b = Battle(seed=4, guardian="automaton", foe_opens=False)
    hp = b.state.foe.hp
    b.ada_cast("SELECT name FROM spells WHERE name = 'Thunderclap'")
    assert b.state.foe.hp == hp


def test_by_hand_is_the_slow_way_and_also_ends_the_trial():
    from magic.automaton import render
    b = Battle(seed=4, guardian="automaton", foe_opens=False)
    for _ in range(80):
        if b.whose_turn == "over":
            break
        if b.whose_turn == "foe":
            b.foe_act()
            continue
        b.state.ada.hp = b.state.ada.max_hp               # keep her standing for the test
        b.ada_cast(render(b.current_request()))
    assert b.winner == "ada" and b.by_hand >= GUARDIANS["automaton"].rules["by_hand_to_win"]


def test_blind_trust_loses_the_trial_more_often_than_reading():
    class Blind(Bot):
        def write(self, battle):
            return battle.ask().sql
    blind = sum(play("automaton", Blind("blind", heals=True, reads_book=True, writes=True),
                     seed).winner == "ada" for seed in range(30))
    reader = sum(play("automaton", competent(), seed).winner == "ada" for seed in range(30))
    assert blind < reader


def test_the_rate_is_persisted_in_the_save_record():
    from save.state import GameState
    state = GameState()
    record = automaton.saved(state.story)
    b = Battle(seed=4, guardian="automaton", foe_opens=False, automaton=record)
    d = b.ask()
    while not d.slip:
        b.last_draft = None
        d = b.ask()
    b.ada_cast(d.intended)
    back = GameState.from_dict(state.to_dict())
    assert back.story["automaton"]["drift"] < automaton.TUNING["trial_rate"]


def test_the_page_drafts_the_task_into_the_editor_and_the_ally_menu_works():
    import pygame
    from engine import render
    from engine.audio import Silent
    from engine.scenes import BattleScene, Game
    pygame.init()
    game = Game(render.Canvas(), seed=2, audio=Silent())
    scene = BattleScene(game, "automaton")
    game.switch(scene)
    while scene.phase != "input":
        game.update(50)
    game.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F9, mod=0))
    assert scene.editor.text.strip().startswith("SELECT") and scene.battle.last_draft
    game.draw()
    automaton.saved(game.state.story)["joined"] = True
    scene2 = BattleScene(game, "slime")
    game.switch(scene2)
    while scene2.phase != "input":
        game.update(50)
    game.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F9, mod=0))
    assert scene2.automaton_page is not None
    game.draw()
    game.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, mod=0))
    assert scene2.automaton_page is None and "FROM" in scene2.editor.text


@pytest.mark.slow
def test_competent_is_in_the_band_and_attack_only_loses():
    """The full evidence: 200 first attempts (python -m pytest --runslow)."""
    assert 0.60 <= win_rate("automaton", "competent", range(200)) <= 0.75
    assert win_rate("automaton", "attack_only", range(100)) < 0.40


def test_the_concept_is_required_and_the_fight_is_winnable():
    assert 0.45 <= win_rate("automaton", "competent", range(40)) <= 0.9
    assert win_rate("automaton", "attack_only", range(20)) < 0.40


def test_an_asked_order_is_part_of_the_answer():
    # Audit: powers 116, 118, 119 were accepted when the request asked for highest first.
    import sqlite3
    from magic.automaton import Draft, judge
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE s (name TEXT, power INT)")
    conn.executemany("INSERT INTO s VALUES (?, ?)", [("a", 116), ("b", 118), ("c", 119), ("d", 3)])
    intended = "SELECT power FROM s ORDER BY power DESC LIMIT 3"
    d = Draft("SELECT power FROM s ORDER BY power DESC LIMIT 2", intended, "limit_cut", {})
    assert judge(d, "SELECT power FROM s WHERE power > 100 ORDER BY power", conn) == "edited"
    assert judge(d, "SELECT power FROM s WHERE power > 100 ORDER BY power DESC", conn) == \
        "correction"


def test_an_unedited_draft_whose_slip_changes_nothing_is_trusted_not_blind():
    from magic.automaton import Draft, judge
    from magic.battle import Battle
    b = Battle(seed=2, guardian="null", foe_opens=False)
    intended = "SELECT id, COALESCE(value, echo) AS value FROM sea WHERE id = 4"
    slipped = "SELECT id, value FROM sea WHERE id = 4"            # 'read' is not NULL
    request = b.current_request()
    draft = Draft(slipped, intended, "no_coalesce", {}, request)
    assert judge(draft, slipped, b.conn) == "trusted"
    blank = "SELECT id, value FROM sea WHERE id = 1"              # here the slip shows
    draft = Draft(blank, intended.replace("= 4", "= 1"), "no_coalesce", {}, request)
    assert judge(draft, blank, b.conn) == "blind"


def test_every_boundary_slip_changes_a_row_that_can_be_seen():
    """Audit: > for >= only teaches with a row exactly on the limit."""
    from magic.automaton import _rows, render, slip
    b = Battle(seed=3, guardian="automaton", foe_opens=False)
    seen = 0
    for i in range(len(b.guardian.tasks)):
        b.task_index = i
        r = b.current_request()
        if "off_by_one" in automaton.applicable(r, b.conn):
            wrong, _ = slip(r, "off_by_one", b.conn, random.Random(1))
            assert _rows(b.conn, render(wrong)) != _rows(b.conn, render(r)), render(r)
            seen += 1
    assert seen >= 2


def test_a_task_answered_by_listing_todays_names_is_right_by_chance_only():
    b = Battle(seed=3, guardian="automaton", foe_opens=False)
    b.task_index = 5                                            # the three strongest, in order
    rows = b.conn.execute("SELECT name, power FROM spells ORDER BY power DESC LIMIT 3").fetchall()
    names = ", ".join(repr(r[0]) for r in rows)
    report = b.ada_cast(f"SELECT name, power FROM spells WHERE name IN ({names}) ORDER BY power DESC")
    assert ("by_chance",) in report.events and b.by_hand == 0


def test_the_ally_menu_offers_only_shapes_it_can_ask_for():
    from magic.automaton import MENU
    assert "reveal" not in MENU and "missing" in MENU and set(MENU) <= set(SHAPES)
