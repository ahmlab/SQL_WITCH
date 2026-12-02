"""An N-gram model of a player's habits (the school build's player model, now over a whole run).

How it works: every cast is reduced to its technique signature (the sorted techniques the guard
found, e.g. "LIMIT+WHERE"; a plain read is "SELECT"). The model counts, for every run of n-1
signatures, which signature came next. predict() returns the most likely next signature after
the latest ones and its probability, with a back-off to shorter contexts when a context was never
seen. NULL uses it to guess what the witch will type next (docs/story/05_automaton_and_null.md).

Must not: never import pygame; never use a random generator (counting is deterministic).

STATUS: train, update, predict with back-off.
"""

from __future__ import annotations

from collections import Counter, defaultdict


def signature(techniques) -> str:
    return "+".join(sorted(techniques)) or "SELECT"


class NGram:
    def __init__(self, n: int = 3):
        self.n = n
        self.counts: dict[tuple, Counter] = defaultdict(Counter)
        self.history: list[str] = []

    def add(self, sig: str) -> None:
        h = self.history
        for k in range(0, self.n):                 # contexts of length 0 .. n-1
            if len(h) >= k:
                self.counts[tuple(h[len(h) - k:])][sig] += 1
        h.append(sig)

    def train(self, signatures) -> "NGram":
        for sig in signatures:
            self.add(sig)
        return self

    def predict(self) -> tuple[str | None, float]:
        h = self.history
        for k in range(min(self.n - 1, len(h)), -1, -1):
            seen = self.counts.get(tuple(h[len(h) - k:]))
            if seen:
                sig, count = max(sorted(seen.items()), key=lambda kv: kv[1])
                return sig, count / sum(seen.values())
        return None, 0.0
