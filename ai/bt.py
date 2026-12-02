"""A small behaviour tree (Champandard; Millington, "AI for Games", ch. 5.4): the Gravedigger's brain.

How it works: a tree of nodes ticked from the root each turn. A Selector tries its children in
order until one succeeds; a Sequence runs them in order until one fails; a Condition checks the
blackboard; an Action proposes an Intent and succeeds. A Chance node succeeds with a probability
(drawn from the battle's rng, so the tree is unpredictable but reproducible by seed). The
blackboard is what the brain perceived this turn. The trace of visited nodes is kept for the F1
overlay.

Must not: never import pygame; never act without returning an Intent (the battle turns it into
SQL, and only that SQL has effects).

STATUS: Selector, Sequence, Condition, Chance, Action, a trace.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Callable


@dataclass
class Tick:
    board: dict
    rng: random.Random
    intent: object = None
    trace: list[str] = field(default_factory=list)


class Node:
    name = "node"

    def run(self, tick: Tick) -> bool:
        raise NotImplementedError


class Selector(Node):
    def __init__(self, name: str, *children: Node):
        self.name, self.children = name, children

    def run(self, tick):
        tick.trace.append(f"?{self.name}")
        return any(child.run(tick) for child in self.children)


class Sequence(Node):
    def __init__(self, name: str, *children: Node):
        self.name, self.children = name, children

    def run(self, tick):
        tick.trace.append(f"->{self.name}")
        return all(child.run(tick) for child in self.children)


class Condition(Node):
    def __init__(self, name: str, test: Callable[[dict], bool]):
        self.name, self.test = name, test

    def run(self, tick):
        ok = bool(self.test(tick.board))
        tick.trace.append(f"{self.name}:{'yes' if ok else 'no'}")
        return ok


class Chance(Node):
    def __init__(self, name: str, p: float):
        self.name, self.p = name, p

    def run(self, tick):
        ok = tick.rng.random() < self.p
        tick.trace.append(f"{self.name}:{'yes' if ok else 'no'}")
        return ok


class Action(Node):
    def __init__(self, name: str, intent):
        self.name, self.intent = name, intent

    def run(self, tick):
        tick.intent = self.intent
        tick.trace.append(f"!{self.name}")
        return True
