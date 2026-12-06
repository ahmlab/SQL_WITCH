"""Count Aggregor and the Barracks of Echoes (Act 1, GROUP BY / HAVING): banners, the brain,
the trick, encounters, puzzles, the road, balance."""

import random

import pytest

from ai.base import RandomBrain
from ai.count_aggregor import (INTENTS, TREE, CountAggregorBrain, legal_intents, raise_target,
                               render_count_aggregor)
from ai.roster import ENCOUNTERS, ORDER
from magic import guard, practice, worldmap
from magic.battle import Battle
from sim.bots import attack_only, competent, play, win_rate

EDGE = ("DELETE FROM muster WHERE rowid IN (SELECT MIN(rowid) FROM muster GROUP BY company "
        "HAVING COUNT(*) = 3)")


def count(seed=1, **kw) -> Battle:
    b = Battle(seed=seed, guardian="count_aggregor", foe_opens=False, **kw)
    return b


# ------------------------------------------------------------------ the banners

def test_every_company_at_quorum_flies_a_banner_and_each_banner_shields_him():
    b = count()
    s = b.state.summons
    assert s["companies"] == {"Bows": 4, "Drums": 2, "Horns": 1, "Pikes": 4, "Shields": 3}
    assert s["banner_names"] == ["Bows", "Pikes", "Shields"] and s["edge"] == 1
    assert b.state.shield == pytest.approx(1 / (1 + 0.6 * 3))


def test_one_deserter_from_a_company_at_quorum_brings_its_banner_down():
    b = count()
    r = b.ada_cast(EDGE)
    assert ("banner_falls", "Shields") in r.events
    assert [e[2] for e in r.events if e[0] == "write_effect"] == ["desert"]
    assert b.state.summons["banners"] == 2 and b.deserted == 1
    assert b.state.shield == pytest.approx(1 / (1 + 0.6 * 2))


def test_a_bigger_company_needs_more_deserters():
    b = count()
    r = b.ada_cast("DELETE FROM muster WHERE name = 'Ash'")
    assert not any(e[0] == "banner_falls" for e in r.events)          # Pikes: 4 -> 3
    assert b.state.summons["companies"]["Pikes"] == 3


def test_his_roll_call_casts_one_spell_per_banner():
    b = count()
    intent = INTENTS["muster"]
    sql = render_count_aggregor(intent, b.state, 1)
    guard.inspect(sql)
    assert "GROUP BY" in sql and "HAVING COUNT(*) >= 3" in sql
    spells = sorted(r[0] for r in b.conn.execute(sql))
    assert spells == ["Pike Wall", "Shield Bash", "Volley"]


def thinned(seed: int, trap: bool = False) -> Battle:
    """Pikes and Shields down to two (one banner left, Bows); her turn ends on one more write,
    so the Count acts next."""
    b = count(seed)
    if trap:
        b.conn.execute("CREATE TRIGGER sent_home AFTER INSERT ON muster BEGIN "
                       "DELETE FROM muster WHERE name = NEW.name; END")
    b.conn.execute("DELETE FROM muster WHERE name IN ('Ash', 'Birch', 'Hal')")
    b.ada_cast("DELETE FROM muster WHERE name = 'Nell'")
    return b


def recruiting_turns(trap: bool = False):
    for seed in range(12):
        b = thinned(seed, trap)
        turn = b.foe_act()
        if "INSERT INTO muster" in turn.sql:
            yield b, turn


def test_a_recruit_raises_a_banner_and_the_battle_says_so():
    b, turn = next(recruiting_turns())
    assert any(e[0] == "banner_rises" for e in turn.report.events)
    assert b.recruited == 1


def test_a_trigger_that_sends_recruits_home_is_a_trick():
    b, turn = next(recruiting_turns(trap=True))
    assert any(r["trick"] == "sent_home" for r in b.rewards)
    assert b.state.summons["banners"] == 1                            # nobody stayed


# ------------------------------------------------------------------ the brain

def test_a_recruit_goes_where_it_raises_a_banner_or_cushions_one():
    board = {"quorum": 3, "companies": {"Drums": 2, "Pikes": 3, "Horns": 1},
             "spare": {"Drums": 1, "Pikes": 1, "Horns": 3}}
    assert raise_target(board) == "Drums"                              # 2 -> 3: a new banner
    board["spare"]["Drums"] = 0
    assert raise_target(board) == "Pikes"                              # 3 -> 4: a cushion
    board["spare"] = {}
    assert raise_target(board) is None


@pytest.mark.parametrize("action", sorted(INTENTS))
def test_every_query_of_his_passes_the_guard(action):
    b = count()
    intent = next(i for i in legal_intents(b.state) if i.action == action)
    if action == "recruit":
        intent.params["company"] = "Drums"
    guard.inspect(render_count_aggregor(intent, b.state, 1))


def test_he_mends_when_low_and_counts_when_he_cannot_pay():
    b = count()
    b.state.foe.hp = int(b.state.foe.max_hp * 0.2)
    picks = {CountAggregorBrain().decide(b.state, random.Random(s)).action for s in range(20)}
    assert "mend" in picks
    b.state.foe.mp = 0
    b.state.summons = dict(b.state.summons, spare={})
    assert CountAggregorBrain().decide(b.state, random.Random(1)).action == "count"


def test_the_brain_beats_a_random_brain():
    def wins(make):
        return sum(play("count_aggregor", competent(), seed, brain=make()).winner == "foe"
                   for seed in range(30))
    assert wins(CountAggregorBrain) >= wins(lambda: RandomBrain(legal_intents))


# ------------------------------------------------------------------ balance

def test_the_concept_is_required_and_the_fight_is_winnable():
    """A quick look (40 fights): the band test with 200 is slow."""
    assert 0.5 <= win_rate("count_aggregor", "competent", range(40)) <= 0.9
    assert win_rate("count_aggregor", "attack_only", range(20)) < 0.40


@pytest.mark.slow
def test_competent_is_in_the_band_and_attack_only_loses():
    assert 0.60 <= win_rate("count_aggregor", "competent", range(200)) <= 0.75
    assert win_rate("count_aggregor", "attack_only", range(100)) < 0.40


# ------------------------------------------------------------------ the road and its practice

def test_the_barracks_are_on_the_road_after_the_archives():
    assert ORDER.index("count_aggregor") == ORDER.index("twin_archivists") + 1
    assert worldmap.REGIONS["barracks"]["built"]
    from save.state import GameState
    state = GameState(at="count_aggregor")
    state.beaten = ["slime", "knight", "sorting_sage", "twin_archivists"]
    assert worldmap.next_region(state) == "barracks"


@pytest.mark.parametrize("encounter", ["bone_swarm", "muster_roll"])
def test_the_barracks_encounters_need_a_count(encounter):
    e = ENCOUNTERS[encounter]
    assert e["concept"] == "GROUP BY"
    kw = dict(foe_opens=False, max_rounds=e["rounds"], rules_of=e["rules"], inventory={})
    won = sum(play(encounter, competent(), s, **kw).winner == "ada" for s in range(10))
    fled = sum(play(encounter, attack_only(), s, **kw).winner == "fled" for s in range(10))
    assert won == 10 and fled == 10


def test_the_barracks_puzzles_need_the_grouping():
    puzzles = {p.id: p for p in practice.load("barracks")}
    assert {"barracks_gate", "barracks_memorial", "barracks_cloze", "barracks_vale"} <= set(puzzles)
    for p in puzzles.values():
        cols, rows = p.expected()
        assert practice.judge(p, cols, rows)
    memorial = puzzles["barracks_memorial"]
    conn = memorial.connect()
    rows = conn.execute(memorial.draft).fetchall()             # every soldier, not every company
    assert not practice.judge(memorial, ["company", "name"], rows)


def test_the_story_has_the_counts_scenes_and_sams_fifth_letter():
    from story.script import get
    nodes = get("act1").nodes
    assert {"count_aggregor_intro", "count_aggregor_victory",
            "count_aggregor_defeat"} <= set(nodes)
    assert "letter_5" in get("letters").nodes


def test_the_advice_counts_the_companies_and_sends_one_home_from_each():
    from magic.advisor import advise
    from sim.bots import first_attempt_satchel
    b = count(seed=3, inventory=first_attempt_satchel("count_aggregor"))
    b.ada_cast("SELECT name, weakness FROM enemies")
    a = advise(b)
    assert a.rule == "disband" and "GROUP BY company HAVING COUNT(*) = 3" in a.sql
    assert ("banner_falls", "Shields") in b.ada_cast(a.sql).events
