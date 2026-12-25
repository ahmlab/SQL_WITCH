"""The result card and the forecast (magic/explain.py): the four answers after a cast."""

from magic.battle import Battle
from magic.explain import card, forecast


def to_ada(b):
    while b.whose_turn == "foe":
        b.foe_act()
    return b


def keys(lines):
    return [k for k, _ in lines]


def test_a_blocked_tide_hit_says_what_was_found_what_blocked_it_and_where_to_look():
    # The audit's case: Tide spells above 30 against Sir Wherewell.
    b = to_ada(Battle(seed=1, guardian="knight"))
    report = b.ada_cast("SELECT name FROM spells WHERE element = 'Tide' AND power > 30 LIMIT 1")
    lines = card(report, b.state)
    assert keys(lines)[0] == "result.card.found" and lines[0][1]["rows"] == 1
    assert "result.card.relevance" in keys(lines)
    assert keys(lines)[-1] == "result.card.look_weakness"


def test_a_short_page_in_the_slime_duel_says_the_shield_held():
    b = to_ada(Battle(seed=2, guardian="slime", foe_opens=False))
    lines = card(b.ada_cast("SELECT name FROM spells LIMIT 1"), b.state)     # page of 2
    assert "result.card.shielded" in keys(lines) and "result.card.landed" in keys(lines)


def test_an_overflow_is_named_with_the_page_it_spilled_from():
    b = to_ada(Battle(seed=2, guardian="dummy", foe_opens=False))
    lines = card(b.ada_cast("SELECT name FROM spells"), b.state)
    assert ("result.card.overflow", {"count": lines[-1][1]["count"], "page": 4}) in lines


def test_the_forecast_reads_without_casting():
    b = to_ada(Battle(seed=2, guardian="slime", foe_opens=False))
    before = (b.state.ada.mp, b.state.foe.hp, b.state.turn)
    seen = forecast(b, "SELECT name FROM spells LIMIT 3")
    assert seen["rows"] == 3 and seen["page"] == 2 and seen["fits"] == 2 and seen["spill"] == 1
    assert seen["damage"] > 0 and (b.state.ada.mp, b.state.foe.hp, b.state.turn) == before
    assert forecast(b, "DELETE FROM spells") is None
