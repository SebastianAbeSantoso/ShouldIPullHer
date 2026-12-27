"""v12: a second search round from what the first one found. Python always runs it, and no model decides.

Pemilih temuan picks at most three things that round one reached, and round two follows every kind of link from them, as v9 does from
the question's names. Pembagi ruang then sets the order in which passages get a place: the start and each first route's best passage,
round two, and only then what is left of round one. Nothing here names a relation, a kind of node or a question.
"""
import re
from copy import copy

import numpy as np
from app.graph import neighbors

from .cards import OF_CHAR, Cards
from .fill import names_in
from .paths import Paths
from .routes import pool


def plain(text):
    return " ".join(re.findall(r"\w+", text.lower().replace("'s", " s").replace("’s", " s")))


class Once:
    """The same encoder, which encodes each text only once."""

    def __init__(self, encoder):
        self.encoder, self.held = encoder, {}

    def __getattr__(self, name):
        return getattr(self.encoder, name)

    def encode(self, texts, *args, **options):
        new = [t for t in dict.fromkeys(texts) if t not in self.held]
        if new:
            self.held.update(zip(new, self.encoder.encode(new, *args, **options)))
        return np.stack([self.held[t] for t in texts])


class Again(Paths):
    """The same finder with other starting points."""

    @classmethod
    def of(cls, finder, starts):
        two = copy(finder)
        two.__class__, two.starts_again = cls, starts
        return two

    def begin(self):
        return self.starts_again

    def routes(self):
        """The routes of each start, worked out once per start, because the graph doesn't change between questions."""
        if len(self.starts_again) == 1:
            shelf = self.index.__dict__.setdefault("graph_routes", {})
            key = self.starts_again[0]
            if key not in shelf:
                shelf[key] = super().routes(), self.way
            found, self.way = shelf[key]
            return found
        found, way, seen = {}, {}, set()
        for start in self.starts_again:
            one = Again.of(self, [start])
            for text, ids in one.routes().items():
                if frozenset(ids) not in seen:
                    seen.add(frozenset(ids))
                    found[text] = list(dict.fromkeys([*found.get(text, []), *ids]))
                    way.setdefault(text, one.way.get(text, text))
        self.way = way
        return found


class Rounds(Paths):
    picks, second, mention, joint, trust, own = 3, 8, 0.9, True, 0.5, 3

    narrow = 0.06
    via = 0.3
    names_all = True

    def __init__(self, facts, encoder, question, **options):
        super().__init__(facts, encoder, question, **options)
        whole, lines = self.count, self.index.__dict__.setdefault("line_tokens", {})

        def by_line(text):
            for line in text.split("\n"):
                if line not in lines:
                    lines[line] = whole(line)
            return sum(lines[line] for line in text.split("\n"))
        self.count, self.count_whole = by_line, whole
        if self.names_all:
            asked = f" {plain(question)} "
            shelf = self.index.__dict__.setdefault("graph_names", {})
            if not shelf:
                shelf.update({n: plain(d["name"]).removeprefix("the ") for n, d in self.graph.nodes(data=True) if d.get("name") and d["kind"] not in ("evidence", "effect") and self.top(n) == n and self.text_of(n)})
            more = [n for n, name in shelf.items() if n not in self.named and len(name) > 3 and f" {name} " in asked]
            self.named = [*self.named, *more]
            self.starts = [*self.named, *(n for n in self.starts if n not in self.named)]

    def holder(self, node):
        """The character or item that a passage's node belongs to."""
        node = self.top(node)
        for relation in OF_CHAR:
            for char, _, _, _ in neighbors(self.graph, node, relation, incoming=True):
                return char
        return node

    def closeness(self):
        if not hasattr(self, "_close"):
            self._close = {e.id: float(x) for x, e in self.index.search(self.encoder, self.query, len(self.index.evidence))}
        return self._close

    def finds(self, ids):
        """Pemilih temuan, first half: everything round one reached, with how close its closest passage is to the question. The question's own names are left out."""
        close, out, link = self.closeness(), {}, {}
        for text in getattr(self, "walked_routes", []) if self.via else []:
            reached = {self.holder(self.nodes[self.index.evidence[i].record_id]) for i in self.found[text]} - set(self.named)
            for node in reached:
                link[node] = max(link.get(node, 0.0), self.via / len(reached))
        for i in ids:
            item = self.index.evidence[i]
            who = [(self.holder(self.nodes[item.record_id]), close.get(i, 0.0))]
            if self.mention:
                who += [(self.facts.chars[n], close.get(i, 0.0) * self.mention) for n in names_in(item.text, self.facts)]
            for node, value in who:
                if node not in self.named:
                    out[node] = max(value + link.get(node, 0.0), out.get(node, -1))
        return dict(sorted(out.items(), key=lambda x: -x[1]))

    def again(self, finds):
        """Pemilih temuan, second half, and round two: the finder and the routes it walks."""
        if not self.joint:
            two = Again.of(self, list(finds)[:self.picks])
            return two, two.near()[:self.second] if two.starts_again else []
        best = []
        for node, value in finds.items():
            one = Again.of(self, [node])
            ranked = one.near()
            cache = self.index.__dict__["route_vectors"]
            for text in ranked:
                score = float(self.asked() @ cache[text]) + self.close * max(self.closeness().get(i, 0) for i in one.found[text]) + self.trust * value - self.narrow * np.log2(len(one.found[text]))
                best.append((score, node, text))
        starts, texts = [], []
        for score, node, text in sorted(best, key=lambda x: -x[0]):
            if node not in starts and len(starts) == self.picks:
                continue
            if node not in starts:
                starts.append(node)
            if text not in texts:
                texts.append(text)
            if len(texts) == self.second:
                break
        two = Again.of(self, starts)
        two.near() if starts else None
        return two, [t for t in texts if t in two.found]

    def asked(self):
        if not hasattr(self, "_asked"):
            self._asked = self.encoder.encode([self.query])[0]
        return self._asked


def room(finder):
    """Both rounds, and Pembagi ruang: (passage ids in the order in which they get a place, a log)."""
    begun = [e.id for e in finder.select()]
    chosen = pool(finder, finder.near())
    tie = Cards(finder).tie
    one = [i for i in finder.shares(chosen, tie) if i not in begun]
    first = [i for i in dict.fromkeys(finder.shares([t], tie)[0] for t in chosen) if i not in begun]
    walked, finder.walked_routes = [*begun, *one], chosen
    finds = finder.finds(walked)
    two, texts = finder.again(finds)
    mine = {i for n in finder.named for i in finder.text_of(n)}
    more = [i for i in two.shares(texts) if i not in begun and i not in mine] if texts else []
    own = sorted((i for i in mine if i not in begun), key=lambda i: -finder.closeness().get(i, 0.0))[:finder.own]
    order = list(dict.fromkeys([*own, *first, *more, *one]))
    return begun, order, dict(chosen=chosen, starts=[finder.name(n) for n in getattr(two, "starts_again", [])], routes=texts, first=first, more=more, walked=walked, finds=[finder.name(n) for n in finds])


def cards_twice(finder):
    """The passage ids in the order of the cards, the text for the writer, and the log."""
    begun, order, log = room(finder)
    maker = Cards(finder)
    ids = maker.fit(begun, order, True)
    return ids, maker.text(ids), log
