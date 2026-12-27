"""Variety (data/variety.json): a guardian reads what a page casts, changes what it asks once it
has been answered twice, and an idea understood hits harder, so no fight is a long repetition."""

from collections import Counter

import pytest

from magic.battle import VARIETY, Battle
from sim.bots import competent, play

STORM = "SELECT s.name FROM spells s JOIN una_ledger u ON u.element = s.element JOIN ivo_ledger i " \
        "ON i.code = u.code WHERE s.kind = 'attack' AND s.mp_cost <= 8 ORDER BY s.power DESC LIMIT 1"
GUARDIANS = VARIETY["guardians"]


def fight(guardian, seed=1):
    b = Battle(seed=seed, guardian=guardian, foe_opens=False)
    b.state.foe.hp = b.state.foe.max_hp = 9000
    return b


def turn(b):
    """Back to Ada, standing and with MP: these tests are about the page, not survival."""
    while b.whose_turn == "foe":
        b.state.ada.hp = b.state.ada.max_hp
        b.foe_act()
    b.state.ada.mp = b.state.ada.max_mp


def braced(report):
    return any(e[0] == "read_before" for e in report.events)


def test_a_cosmetic_column_does_not_make_a_page_new():
    b = fight("sorting_sage")
    sql = "SELECT name FROM spells WHERE name = 'Glacial Spike'"
    for _ in range(VARIETY["repeat_after"]):
        turn(b)
        b.ada_cast(sql)
    turn(b)
    assert braced(b.ada_cast(sql.replace("SELECT name", "SELECT name, power")))


def test_a_heal_in_between_does_not_make_the_page_new():
    b = fight("sorting_sage")
    sql = "SELECT name FROM spells WHERE name = 'Glacial Spike'"
    for _ in range(VARIETY["repeat_after"]):
        turn(b)
        b.ada_cast(sql)
        turn(b)
        b.ada_cast("SELECT name FROM spells WHERE name = 'Mend'")
    turn(b)
    assert braced(b.ada_cast(sql))


def test_other_spells_are_another_page():
    b = fight("sorting_sage")
    for _ in range(VARIETY["repeat_after"]):
        turn(b)
        b.ada_cast("SELECT name FROM spells WHERE name = 'Glacial Spike'")
    turn(b)
    assert not braced(b.ada_cast("SELECT name FROM spells WHERE name = 'Frozen Spear'"))


@pytest.mark.parametrize("seed", range(5))
def test_the_twins_renumber_after_two_joined_pages(seed):
    b = fight("twin_archivists", seed)
    for _ in range(VARIETY["repeat_after"]):
        turn(b)
        before = b.open_elements()
        b.ada_cast(STORM)
        assert b.joined
    turn(b)
    assert b.open_elements() != before
    assert "UPDATE ivo_ledger" in " ".join(b.state.foe_book)


def test_an_idea_understood_hits_harder_up_to_a_limit():
    b = fight("twin_archivists")
    percents = []
    for _ in range(14):
        turn(b)
        percents += [e[1] for e in b.ada_cast(STORM).events if e[0] == "idea"]
    assert percents == sorted(set(percents)) and percents[0] > 0
    assert percents[-1] == round((VARIETY["idea"]["max"] - 1) * 100)


def test_a_wrong_answer_earns_nothing():
    b = fight("twin_archivists")
    for _ in range(4):
        turn(b)
        closed = "Fire" if "Fire" not in b.open_elements() else "Tide"
        r = b.ada_cast(f"SELECT name FROM spells WHERE element = '{closed}' AND mp_cost = 3")
        assert not [e for e in r.events if e[0] == "idea"]


@pytest.mark.parametrize("guardian", GUARDIANS)
def test_no_fight_is_a_long_repetition(guardian):
    """Audit: 70 rounds against the twins, 56 of 71 queries the same JOIN; 17 of 25 were
    Blessing against the Chronomancer."""
    rounds, repeats = [], []
    for seed in range(16):
        pages = Counter()
        cast = Battle.ada_cast

        def spy(self, sql):
            report = cast(self, sql)
            if report.casts:
                pages[tuple(sorted(c.spell for c in report.casts))] += 1
            return report
        Battle.ada_cast = spy
        try:
            b = play(guardian, competent(), seed)
        finally:
            Battle.ada_cast = cast
        rounds.append(b.state.turn)
        repeats.append(max(pages.values(), default=0))
    assert sum(rounds) / len(rounds) <= 13, rounds
    assert sum(repeats) / len(repeats) <= 6, repeats


def test_a_guardian_loses_patience_so_a_fight_cannot_be_healed_for_ever():
    b = fight("architect")
    calm = b.impatience()
    b.state.turn = VARIETY["patience"]["rounds"] + 4
    assert calm == 1.0
    assert b.impatience() == pytest.approx(1 + 4 * VARIETY["patience"]["step"])


def test_the_lesson_duels_and_the_trials_keep_their_patience():
    for key in ("slime", "knight", "automaton", "null", "dummy"):
        b = Battle(seed=1, guardian=key)
        b.state.turn = 40
        assert b.impatience() == 1.0
