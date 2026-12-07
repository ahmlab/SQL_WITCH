"""The Nested Lich and the Crypt (Act 1, subqueries): its rule, the brain, the trick,
encounters, puzzles, the road, act1_end, balance."""

import random

import pytest

from ai.base import RandomBrain
from ai.nested_lich import (KIND, Model, NestedLichBrain, legal_intents, new_rule,
                            render_nested_lich, search)
from ai.roster import ENCOUNTERS, ORDER
from magic import guard, practice, worldmap
from magic.battle import Battle
from sim.bots import attack_only, competent, play, win_rate

INSIDE = "mp_cost < (SELECT AVG(mp_cost) FROM spells WHERE element = 'Fire')"


def lich(seed=1, **kw) -> Battle:
    return Battle(seed=seed, guardian="nested_lich", foe_opens=False, **kw)


def attack_names(b: Battle, where: str = "") -> list[str]:
    sql = f"SELECT name FROM spells WHERE kind = 'attack' {where} ORDER BY power DESC LIMIT 2"
    return [r[0] for r in b.conn.execute(sql)]


# ------------------------------------------------------------------ the rule

def test_its_rule_is_a_value_inside_a_value():
    b = lich()
    s = b.state.summons
    assert s["rule"] == "mp_cost below Fire" and s["ruled"]
    inside = {r[0] for r in b.conn.execute(f"SELECT name FROM spells WHERE {INSIDE}")}
    assert set(b.state.open_spells) == inside and 0 < len(inside) < 80


def test_a_page_inside_its_rule_hits_fully_and_one_outside_is_warded():
    b = lich()
    names = attack_names(b, f"AND {INSIDE}")
    r = b.ada_cast(f"SELECT name FROM spells WHERE name IN ('{names[0]}')")
    assert r.events[0][0] == "kept_rule" and b.kept
    full = b.state.foe.max_hp - b.state.foe.hp

    b = lich()
    outside = attack_names(b, f"AND NOT ({INSIDE})")
    r = b.ada_cast(f"SELECT name FROM spells WHERE name IN ('{outside[0]}')")
    assert r.events[0][0] == "broke_rule" and r.events[0][2] == 25 and b.strayed == 1
    assert full > 0 and b.state.foe.max_hp - b.state.foe.hp < full


def test_after_she_keeps_its_rule_it_rewrites_it_against_her_page():
    for seed in range(20):
        b = lich(seed)
        names = attack_names(b, f"AND {INSIDE}")
        b.ada_cast(f"SELECT name FROM spells WHERE name IN ('{names[0]}', '{names[1]}')")
        if b.winner:
            continue
        turn = b.foe_act()
        if "UPDATE lich_rule" in turn.sql:
            assert b.rewritten == 1
            assert b.state.summons["rule"] != "mp_cost below Fire"
            passes = set(b.state.open_spells)
            assert sum(n in passes for n in names) <= 1            # her page no longer fits
            return
    pytest.fail("the Lich never rewrote its rule after a page that kept it")


def test_emptying_its_rule_is_a_trick_and_lifts_the_ward():
    b = lich()
    b.ada_cast("DELETE FROM lich_rule")
    b.foe_act()
    assert any(r["trick"] == "unwritten" for r in b.rewards)
    assert b.state.open_spells is None and not b.state.summons["ruled"]


# ------------------------------------------------------------------ the brain

@pytest.mark.parametrize("action", sorted(KIND))
def test_every_query_of_its_passes_the_guard(action):
    b = lich()
    intent = next(i for i in legal_intents(b.state) if i.action == action)
    if action == "rewrite":
        intent.params["rule"] = "power above Storm"
    sql = render_nested_lich(intent, b.state, 1)
    guard.inspect(sql)
    if action in ("siphon", "whisper", "lattice"):
        assert "(SELECT" in sql
        assert b.conn.execute(sql).fetchall()


def test_its_new_rule_keeps_out_the_most_of_her_last_page():
    b = lich()
    b.state.summons = dict(b.state.summons, fit={"mp_cost below Fire": 2, "power above Light": 0,
                                                 "power below Frost": 1})
    assert new_rule(b.state) == "power above Light"


def test_the_search_prefers_mending_when_it_is_nearly_down():
    model = Model(me=40, mp=70, max_hp=850, her=120, keep=0.8, ward=0, share=0.25)
    root = search(model, random.Random(3), iterations=300)
    best = max(root.children, key=lambda c: c.visits).move
    assert best in ("mend", "veil")


def test_the_brain_beats_a_random_brain():
    def wins(make):
        return sum(play("nested_lich", competent(), seed, brain=make()).winner == "foe"
                   for seed in range(30))
    assert wins(NestedLichBrain) >= wins(lambda: RandomBrain(legal_intents))


# ------------------------------------------------------------------ balance

def test_the_concept_is_required_and_the_fight_is_winnable():
    """A quick look (40 fights): the band test with 200 is slow."""
    assert 0.5 <= win_rate("nested_lich", "competent", range(40)) <= 0.9
    assert win_rate("nested_lich", "attack_only", range(20)) < 0.40


@pytest.mark.slow
def test_competent_is_in_the_band_and_attack_only_loses():
    assert 0.60 <= win_rate("nested_lich", "competent", range(200)) <= 0.75
    assert win_rate("nested_lich", "attack_only", range(100)) < 0.40


# ------------------------------------------------------------------ the road and its practice

def test_the_crypt_is_on_the_road_after_the_barracks():
    assert ORDER.index("nested_lich") == ORDER.index("count_aggregor") + 1
    assert worldmap.REGIONS["crypt"]["built"]
    from save.state import GameState
    state = GameState(at="nested_lich")
    state.beaten = ["slime", "knight", "sorting_sage", "twin_archivists", "count_aggregor"]
    assert worldmap.next_region(state) == "crypt"


@pytest.mark.parametrize("encounter", ["nested_doll", "echo_bat"])
def test_the_crypt_encounters_keep_a_rule(encounter):
    e = ENCOUNTERS[encounter]
    assert e["concept"] == "SUBQUERY" and "lich_rule" in e["tables"]
    kw = dict(foe_opens=False, max_rounds=e["rounds"], rules_of=e["rules"], inventory={})
    won = sum(play(encounter, competent(), s, **kw).winner == "ada" for s in range(10))
    assert won == 10
    b = Battle(seed=1, guardian=encounter, **kw)
    assert b.state.open_spells and b.state.summons["ruled"]


def test_the_crypt_puzzles_need_a_value_inside_a_value():
    puzzles = {p.id: p for p in practice.load("crypt")}
    assert {"crypt_line", "crypt_inner", "crypt_cloze", "crypt_street", "crypt_kit"} <= set(puzzles)
    for p in puzzles.values():
        cols, rows = p.expected()
        assert practice.judge(p, cols, rows)
    inner = puzzles["crypt_inner"]
    conn = inner.connect()
    cols, rows = inner.expected()
    assert len(rows) == 7
    typed = conn.execute("SELECT name FROM households WHERE income < 30").fetchall()
    assert not practice.judge(inner, ["name"], typed)


def test_the_story_has_the_lichs_scenes_the_end_of_act_1_and_sams_sixth_letter():
    from story.script import ScriptRunner, get
    nodes = get("act1").nodes
    assert {"nested_lich_intro", "nested_lich_victory", "nested_lich_defeat",
            "nested_lich_after", "act1_end"} <= set(nodes)
    lines = [l.text for l in ScriptRunner(get("act1"), "nested_lich_after", {}).lines()]
    assert "{first_query}" in lines and "{best_query}" in lines
    assert "You wrote this. Nobody else did." in lines
    assert "letter_6" in get("letters").nodes


def test_act1_end_reads_back_her_own_queries():
    from save.stats import best_cast
    from story.scenes import quoted
    log = [{"sql": "SELECT * FROM enemies", "techniques": [], "cast": 0, "scry": True},
           {"sql": "SELECT name FROM spells LIMIT 1", "techniques": ["LIMIT"], "cast": 1},
           {"sql": "SELECT name FROM spells WHERE power < (SELECT AVG(power) FROM spells) "
                   "ORDER BY power DESC LIMIT 2", "techniques": ["LIMIT", "ORDER BY", "SUBQUERY",
                                                                  "WHERE"], "cast": 2},
           {"sql": "SELEC oops", "miscast": True}]
    best = best_cast(log)
    assert best.startswith("SELECT name FROM spells WHERE power < (SELECT AVG(power)")
    line = quoted({"markup": "Grimoire: {best_query}", "text": "{best_query}"},
                  {"best_query": best + " {color gold}"})
    assert line["text"].startswith("SELECT name") and "{" not in line["text"]
    assert best_cast([]) is None


def test_the_advice_puts_its_rule_inside_the_where():
    from magic.advisor import advise
    from sim.bots import first_attempt_satchel
    b = lich(seed=3, inventory=first_attempt_satchel("nested_lich"))
    b.ada_cast("SELECT name, weakness FROM enemies")
    a = advise(b)
    assert a.rule == "attack" and INSIDE in a.sql
    r = b.ada_cast(a.sql)
    assert r.events[0][0] == "kept_rule"
