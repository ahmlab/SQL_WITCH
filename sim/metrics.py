"""Balance and evidence per guardian (prompt 09 §4): python -m sim.metrics [--fights N]

For every guardian of the roster it plays N first attempts with each simulated player and
reports: the win rates (competent must be in 60-75%, attack-only must lose), the mean battle
length in rounds, the entropy of the guardian's actions (bits: 0 is a clock, higher is less
predictable) and the mutual information between the witch's last technique and the guardian's
next action (bits: how much the guardian reacts to what she does). These are the school
build's evaluation metrics, now for every fight.

Must not: never import pygame; never use the battle's rng for anything but the battle.

STATUS: win rates, length, action entropy, mutual information, a table on the terminal.
"""

from __future__ import annotations

import argparse
import math
from collections import Counter

from ai.ngram import signature
from magic.battle import Battle
from magic.guard import Miscast
from sim.bots import BOTS, first_attempt_satchel


def entropy(counts: Counter) -> float:
    n = sum(counts.values())
    return -sum(c / n * math.log2(c / n) for c in counts.values() if c) if n else 0.0


def mutual_information(pairs: list[tuple]) -> float:
    """I(X; Y) in bits for a list of (x, y) observations."""
    n = len(pairs)
    if not n:
        return 0.0
    joint = Counter(pairs)
    px = Counter(x for x, _ in pairs)
    py = Counter(y for _, y in pairs)
    return sum(c / n * math.log2((c / n) / ((px[x] / n) * (py[y] / n)))
               for (x, y), c in joint.items())


def observe(guardian: str, bot_name: str, seeds) -> dict:
    wins, rounds, actions, pairs = 0, [], Counter(), []
    for seed in seeds:
        bot = BOTS[bot_name]()
        battle = Battle(seed=seed, guardian=guardian, inventory=first_attempt_satchel(guardian))
        last = "none"
        for _ in range(400):
            if battle.whose_turn == "over":
                break
            if battle.whose_turn == "ada":
                try:
                    report = battle.ada_cast(bot(battle))
                    last = signature(report.runes)
                except Miscast:
                    battle.ada_cast("SELECT name FROM spells WHERE name = 'nothing'")
            else:
                turn = battle.foe_act()
                action = str(turn.reasoning.get("intent", "?"))
                actions[action] += 1
                pairs.append((last, action))
        wins += battle.winner == "ada"
        rounds.append(battle.state.turn)
    return {"win": wins / len(seeds), "rounds": sum(rounds) / len(rounds),
            "entropy": entropy(actions), "mi": mutual_information(pairs)}


def report(guardians, fights: int = 60) -> list[dict]:
    out = []
    for g in guardians:
        comp = observe(g, "competent", range(fights))
        attack = observe(g, "attack_only", range(max(10, fights // 3)))
        out.append({"guardian": g, "competent": comp["win"], "attack_only": attack["win"],
                    "rounds": comp["rounds"], "entropy": comp["entropy"], "mi": comp["mi"]})
    return out


def main(argv=None) -> int:
    from ai.roster import ACT2, ORDER
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fights", type=int, default=60)
    args = parser.parse_args(argv)
    print(f"{'guardian':<14}{'competent':>10}{'attack':>8}{'rounds':>8}{'H bits':>8}{'MI bits':>9}")
    for row in report(list(ORDER) + sorted(ACT2), args.fights):
        print(f"{row['guardian']:<14}{row['competent']:>10.2f}{row['attack_only']:>8.2f}"
              f"{row['rounds']:>8.1f}{row['entropy']:>8.2f}{row['mi']:>9.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
