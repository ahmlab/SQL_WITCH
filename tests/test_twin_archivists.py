"""The Twin Archivists and the Twin Archives (Act 1, JOIN): the ward, the brain, the trick,
encounters, puzzles, the road, balance."""

import random

import pytest

from ai.base import RandomBrain
from ai.roster import ENCOUNTERS, ORDER
from ai.twin_archivists import (MOVES, TwinArchivistsBrain, legal_intents,
                                render_twin_archivists, values)
from magic import guard, practice, worldmap
from magic.battle import Battle
from sim.bots import attack_only, competent, play, win_rate

JOINED = ("SELECT s.name FROM spells s JOIN una_ledger u ON u.element = s.element "
          "JOIN ivo_ledger i ON i.code = u.code WHERE s.kind = 'attack' "
          "ORDER BY s.power DESC LIMIT 1")
FROST = "SELECT name FROM spells WHERE name = 'Glacial Spike'"


def twins(seed=1, **kw) -> Battle:
    b = Battle(seed=seed, guardian="twin_archivists", **kw)
    while b.whose_turn == "foe":
        b.foe_act()
    return b


def hit(report) -> int:
    return next(e[5] for e in report.events if e[0] == "cast")


# ------------------------------------------------------------------ the ward

def test_the_open_element_is_what_the_two_ledgers_agree_on():
    b = twins()
    assert b.open_elements() == ("Nature",)            # C2 is in both ledgers
    assert b.state.summons["open"] == ["Nature"]


def test_a_spell_of_the_open_element_hits_fully_and_others_for_a_share():
    joined, frost = twins(seed=4), twins(seed=4)
    a = joined.ada_cast("SELECT name FROM spells WHERE name = 'Vine Spear'")
    b = frost.ada_cast(FROST)
    assert a.events[0] == ("joined", "Nature")
    assert b.events[0] == ("unjoined", "Nature", 30)
    assert hit(b) < hit(a) * 0.5                       # Glacial Spike is a little stronger
    assert joined.joined and not frost.joined and frost.unjoined == 1


def test_a_look_is_not_judged_by_the_ledgers():
    b = twins()
    r = b.ada_cast("SELECT u.element FROM una_ledger u JOIN ivo_ledger i ON i.code = u.code")
    assert not any(e[0] in ("joined", "unjoined") for e in r.events)
    assert r.rows == [("Nature",)]


def test_a_renumbering_moves_the_open_element_and_a_joined_page_follows_it():
    b = twins()
    b.conn.execute("UPDATE ivo_ledger SET code = 'A1' WHERE note = 'today'")
    b._perceive_ledgers()
    assert b.state.open_elements == ("Fire",)
    r = b.ada_cast(JOINED)
    assert r.events[0] == ("joined", "Fire")           # the JOIN found the new element itself


def test_breaking_their_moves_table_is_a_trick():
    b = twins()
    r = b.ada_cast("DELETE FROM twin_moves")
    assert [t.id for t in r.tricks] == ["no_partner"]
    hp = b.state.ada.hp
    while b.whose_turn == "foe":
        turn = b.foe_act()
        if "twin_moves" in turn.sql:                   # a JOIN with no partner: nothing cast
            assert not any(e[0] == "cast" for e in turn.report.events)
    assert b.state.ada.hp == hp


# ------------------------------------------------------------------ the brain

@pytest.mark.parametrize("move", sorted(MOVES))
def test_every_move_is_a_join_that_passes_the_guard_and_finds_its_spell(move):
    b = twins()
    intent = next(i for i in legal_intents(b.state) if i.action == move)
    sql = render_twin_archivists(intent, b.state, 1)
    guard.inspect(sql)
    assert "JOIN twin_moves" in sql
    assert b.conn.execute(sql).fetchall() == [(MOVES[move],)]


def test_the_renumbering_is_an_update_with_a_code_from_the_battle_rng():
    b = twins()
    intent = next(i for i in legal_intents(b.state) if i.action == "renumber")
    intent.params["code"] = "H6"
    sql = render_twin_archivists(intent, b.state, 1)
    guard.inspect(sql)
    assert sql.startswith("UPDATE ivo_ledger")


def test_it_renumbers_when_she_has_found_the_element_by_hand_but_not_against_a_join():
    b = twins()
    b.state.summons = dict(b.state.summons, joined=True, join_cast=False)
    by_hand = values(b.state)
    b.state.summons["join_cast"] = True
    against_join = values(b.state)
    gap = lambda v: v["renumber"] - max(v[m] for m in MOVES)
    assert gap(by_hand) > gap(against_join)


def test_it_is_deterministic_and_never_chooses_what_it_cannot_pay_for():
    b = twins()
    picks = {TwinArchivistsBrain().decide(b.state, random.Random(s)).action for s in range(20)}
    assert len(picks) == 1                             # expectimax: the best value, every time
    b.state.foe.mp = 3
    v = values(b.state)
    assert v["verdict"] == float("-inf") and v["mend"] == float("-inf")
    assert TwinArchivistsBrain().decide(b.state, random.Random(1)).action in ("strike",
                                                                              "renumber")


def test_the_brain_beats_a_random_brain():
    def wins(make):
        return sum(play("twin_archivists", competent(), seed, brain=make()).winner == "foe"
                   for seed in range(30))
    assert wins(TwinArchivistsBrain) >= wins(lambda: RandomBrain(legal_intents))


# ------------------------------------------------------------------ balance

def test_the_concept_is_required_and_the_fight_is_winnable():
    """A quick look (40 fights): the band test with 200 is slow."""
    assert 0.5 <= win_rate("twin_archivists", "competent", range(40)) <= 0.9
    assert win_rate("twin_archivists", "attack_only", range(20)) < 0.40


@pytest.mark.slow
def test_competent_is_in_the_band_and_attack_only_loses():
    assert 0.60 <= win_rate("twin_archivists", "competent", range(200)) <= 0.75
    assert win_rate("twin_archivists", "attack_only", range(100)) < 0.40


# ------------------------------------------------------------------ the road and its practice

def test_the_archives_are_on_the_road_after_the_library():
    assert ORDER.index("twin_archivists") == ORDER.index("sorting_sage") + 1
    assert worldmap.REGIONS["archives"]["built"]
    from save.state import GameState
    state = GameState(at="twin_archivists")
    state.beaten = ["slime", "knight", "sorting_sage"]
    assert worldmap.next_region(state) == "archives"


@pytest.mark.parametrize("encounter", ["paired_wisps", "lost_twin"])
def test_the_archives_encounters_need_a_join(encounter):
    e = ENCOUNTERS[encounter]
    assert e["concept"] == "JOIN"
    kw = dict(foe_opens=False, max_rounds=e["rounds"], rules_of=e["rules"], inventory={})
    won = sum(play(encounter, competent(), s, **kw).winner == "ada" for s in range(10))
    fled = sum(play(encounter, attack_only(), s, **kw).winner == "fled" for s in range(10))
    assert won == 10 and fled == 10


def test_the_archives_puzzles_need_the_join():
    puzzles = {p.id: p for p in practice.load("archives")}
    assert {"archive_sender", "archive_match", "archive_unanswered"} <= set(puzzles)
    for p in puzzles.values():
        cols, rows = p.expected()
        assert practice.judge(p, cols, rows)
    left = puzzles["archive_unanswered"]
    conn = left.connect()
    inner = conn.execute(left.draft).fetchall()            # the answered ones only
    assert not practice.judge(left, ["subject"], inner)


def test_the_story_has_the_twins_scenes_juno_and_sams_fourth_letter():
    from story.script import get
    nodes = get("act1").nodes
    assert {"twin_archivists_intro", "twin_archivists_victory",
            "twin_archivists_defeat"} <= set(nodes)
    assert {"juno_talk", "juno_leave"} <= set(get("hearth").nodes)
    assert "letter_4" in get("letters").nodes
    from magic.hearth import DATA
    juno = next(c for c in DATA["companions"] if c["id"] == "juno")
    assert juno["joins_after"] == "twin_archivists"


def test_the_advice_joins_its_attack_to_both_ledgers():
    from magic.advisor import advise
    from sim.bots import first_attempt_satchel
    b = twins(seed=3, inventory=first_attempt_satchel("twin_archivists"))
    b.ada_cast("SELECT name, weakness FROM enemies")
    a = advise(b)
    assert a.rule == "attack" and "JOIN ivo_ledger" in a.sql
    assert b.ada_cast(a.sql).events[0][0] == "joined"
