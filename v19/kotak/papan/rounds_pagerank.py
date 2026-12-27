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
    picks, second, mention, joint, trust, own = 3, 5, 0.0, False, 0.0, 0

    narrow = 0.0
    narrow_one = 0.0
    via = 0.0
    fuse = None
    seeds, seeded, stay, flat = 5, 0.5, 0.5, 10
    again_on = True
    clauses = False
    names_all = False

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

    def near(self):
        ranked = super().near()
        if not self.narrow_one:
            return ranked
        cache, close = self.index.__dict__["route_vectors"], self.closeness()
        question = self.encoder.encode([self.query])[0]
        return sorted(ranked, key=lambda t: -(float(question @ cache[t]) + self.close * max(close.get(i, 0) for i in self.found[t]) - self.narrow_one * np.log2(len(self.found[t]))))

    def holder(self, node):
        """The character or item that a passage's node belongs to."""
        node = self.top(node)
        for relation in OF_CHAR:
            for char, _, _, _ in neighbors(self.graph, node, relation, incoming=True):
                return char
        return node

    def closeness(self):
        if not hasattr(self, "_close"):
            self._close = {}
            for piece in self.said():
                for x, e in self.index.search(self.encoder, piece, len(self.index.evidence)):
                    self._close[e.id] = max(float(x), self._close.get(e.id, -1))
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
                score = max(float(p @ cache[text]) for p in self.asked()) + self.close * max(self.closeness().get(i, 0) for i in one.found[text]) + self.trust * value - self.narrow * np.log2(len(one.found[text]))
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

    def tied(self):
        """How strongly the graph ties each passage to where the question starts: weight spreads out over the links, and a link that leads to
        many things hands each of them little (personalized PageRank, as in HippoRAG). The start is what the question names, and the closest passages."""
        shelf = self.index.__dict__.setdefault("spread", {})
        if not shelf:
            keys = list(self.graph.nodes)
            at, step = {n: i for i, n in enumerate(keys)}, np.zeros((len(keys), len(keys)), np.float32)
            for n in keys:
                for src, _, dst, _ in neighbors(self.graph, n):
                    step[at[src], at[dst]] = step[at[dst], at[src]] = 1
            shelf.update(at=at, step=step / np.maximum(step.sum(0), 1), place={i: at[self.nodes[e.record_id]] for i, e in self.index.evidence.items()})
        at, close = shelf["at"], self.closeness()
        start = np.zeros(len(at), np.float32)
        top = sorted(close, key=lambda i: -close[i])[:self.seeds if self.named else max(self.seeds, 5)]
        share = self.seeded if self.named and top else 1.0
        for n in self.named:
            start[at[n]] += (1 - share if top else 1.0) / len(self.named)
        for i in top:
            start[shelf["place"][i]] += share * close[i] / sum(close[j] for j in top)
        held = start
        for _ in range(20):
            held = (1 - self.stay) * start + self.stay * shelf["step"] @ held
        return {i: float(held[p]) for i, p in shelf["place"].items()}

    def share_room(self, order, begun):
        """Pembagi ruang with more than one list: a passage that stands high in several lists comes first."""
        lists = [order, *(sorted(s, key=lambda i: -s[i])[:150] for s in (self.tied(), self.closeness()))]
        worth = {}
        for weight, ranked in zip(self.fuse, lists):
            for place, i in enumerate(ranked, 1) if weight else ():
                worth[i] = worth.get(i, 0.0) + weight / (self.flat + place)
        return sorted((i for i in worth if i not in begun), key=lambda i: -worth[i])

    def said(self):
        """The whole question, and each clause of at least four words."""
        cut = [p.strip() for p in re.split(r"[.?!,;:]+", self.query)] if self.clauses else []
        return list(dict.fromkeys([self.query, *(p for p in cut if len(p.split()) > 3)]))

    def asked(self):
        if not hasattr(self, "_asked"):
            self._asked = [self.encoder.encode([p])[0] for p in self.said()]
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
    two, texts = finder.again(finds) if finder.again_on else (None, [])
    mine = {i for n in finder.named for i in finder.text_of(n)}
    more = [i for i in two.shares(texts) if i not in begun and i not in mine] if texts else []
    own = sorted((i for i in mine if i not in begun), key=lambda i: -finder.closeness().get(i, 0.0))[:finder.own]
    order = list(dict.fromkeys([*own, *first, *more, *one]))
    if finder.fuse:
        order = finder.share_room(order, begun)
    return begun, order, dict(chosen=chosen, starts=[finder.name(n) for n in getattr(two, "starts_again", [])], routes=texts, first=first, more=more, walked=walked, finds=[finder.name(n) for n in finds])


def cards_twice(finder):
    """The passage ids in the order of the cards, the text for the writer, and the log."""
    begun, order, log = room(finder)
    maker = Cards(finder)
    ids = maker.fit(begun, order, True)
    return ids, maker.text(ids), log
