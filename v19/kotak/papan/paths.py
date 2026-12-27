"""v9: routes from every kind of link in the graph. Nothing here names a relation, a kind of node or a question.

A node that only one other node has (a skill, an upgrade, a build, a role) is part of that node. From the start and its parts,
Python follows every link, and from what it reaches every link once more. Routes of the same type are one route, and one
sentence form puts the graph's own names for the links into words. FAISS shortlists, as in v7.
"""
from collections import defaultdict
from itertools import zip_longest

from app.graph import neighbors

from .routes import HELP, Finder

KINDS = {"char": "character", "psyche": "upgrade", "stats": "stat"}
NAMES = 6


def words(relation):
    return relation.removeprefix("HAS_").replace("_", " ").lower()


class Paths(Finder):
    close = 0.5
    by_route = True

    def kept(self, name, node, make):
        """The graph doesn't change between questions, so what follows from it is worked out once."""
        shelf = self.index.__dict__.setdefault("graph_" + name, {})
        if node not in shelf:
            shelf[node] = make()
        return shelf[node]

    def edges(self, node):
        """Every link of this node, both ways: (relation, the other side, does it point here)."""
        ends = lambda incoming: [(r, src if incoming else dst, incoming) for src, r, dst, _ in neighbors(self.graph, node, incoming=incoming)]
        return self.kept("edges", node, lambda: [e for incoming in (False, True) for e in ends(incoming) if self.graph.nodes[e[1]]["kind"] != "evidence"])

    def whole(self, node):
        """What this node is part of, or None: the one node that has it, when no other link leads to it."""
        came = [(r, n) for r, n, incoming in self.edges(node) if incoming]
        return came[0][1] if len(came) == 1 and came[0][0].startswith("HAS_") else None

    def pieces(self, node):
        """The node and everything that is part of it."""
        return self.kept("pieces", node, lambda: self.gather(node))

    def gather(self, node):
        out = [node]
        for n in out:
            out += [m for r, m, incoming in self.edges(n) if not incoming and m not in out and self.whole(m) == n]
        return out

    def top(self, node):
        return self.kept("top", node, lambda: self.climb(node))

    def climb(self, node):
        while (up := self.whole(node)) is not None:
            node = up
        return node

    def text_here(self, node):
        """What the link leads to: the node's text and that of whatever it is part of, like the character behind a build."""
        return self.kept("text", node, lambda: list(dict.fromkeys(i for n in [node, *self.pieces(self.top(node))] for i in self.text_of(n))))

    def listed(self, nodes):
        names = list(dict.fromkeys(self.name(self.top(n)) for n in nodes))
        return ", ".join(names[:NAMES]) + (" and others" if len(names) > NAMES else "")

    def routes(self):
        found, self.way = {}, {}
        for start in self.begin():
            name, first, second = self.name(start), defaultdict(list), defaultdict(list)
            for piece in self.pieces(start):
                for relation, hub, incoming in self.edges(piece):
                    if self.top(hub) == start or self.whole(piece) == hub:
                        continue
                    first[relation, incoming].append(hub)
                    for again, other, back in self.edges(hub):
                        if self.top(other) != start and (self.top(other) != self.top(hub) or not self.text_of(hub)):
                            second[again, back, self.graph.nodes[other]["kind"]].append((relation, hub, other))
            for (relation, incoming), hubs in first.items():
                text = self.say(name, relation, hubs)
                self.way[text] = f"{name} {words(relation)} {self.listed(hubs)}"
                self.put(found, text, [i for h in hubs if self.text_of(h) for i in self.text_here(h)])
            for (again, back, kind), steps in second.items():
                by_hubs = defaultdict(list)
                for relation, hub, other in steps:
                    by_hubs[frozenset(h for r, h, _ in steps if r == relation)].append((relation, hub, other))
                for steps in by_hubs.values():
                    relations, hubs, others = zip(*steps)
                    text = self.say(name, relations[0], hubs, again, back, kind)
                    self.way[text] = f"{name} {words(relations[0])} {self.listed(hubs)} {words(again)}"
                    self.put(found, text, [i for o in others for i in self.text_of(o)])
            self.effects(found, start)
        kept, seen = {}, set()
        for text, ids in found.items():
            if frozenset(ids) not in seen:
                seen.add(frozenset(ids))
                kept[text] = ids
        return kept

    def say(self, name, relation, hubs, again=None, back=False, kind=""):
        """One route in words. Every kind of link goes through the same sentence: what is at the end comes first, without the names on the way."""
        here = KINDS.get(self.graph.nodes[hubs[0]]["kind"], self.graph.nodes[hubs[0]]["kind"])
        if again is None:
            return f"the {here} for {name}, {words(relation)}"
        kinds = KINDS.get(kind, kind) + "s"
        return f"other {kinds} with the same {here} as {name}" if back else f"the {kinds} of the {here} for {name}"

    def near(self):
        """The routes, closest to the question first: by their words, and by the closest passage that they lead to."""
        ranked = super().near()
        cache, question = self.index.__dict__["route_vectors"], self.encoder.encode([self.query])[0]
        passage = {e.id: float(x) for x, e in self.index.search(self.encoder, self.query, len(self.index.evidence))}
        return sorted(ranked, key=lambda t: -(float(question @ cache[t]) + self.close * max(passage.get(i, 0) for i in self.found[t])))

    def shares(self, chosen, tie=lambda i: 0):
        """What the walked routes reach: each route's first passage, then each route's second, and so on. A wide route can't fill the room alone.
        Within a route, what the graph connects to the question's names goes first, then what is closest to the question."""
        lists = []
        for text in chosen:
            scores = {e.id: float(x) for x, e in self.index.search(self.encoder, f"{self.query} {self.way.get(text, text)}", len(self.index.evidence))}
            lists.append(sorted(self.found[text], key=lambda i: (tie(i), -scores.get(i, -1), i)))
        return list(dict.fromkeys(i for turn in zip_longest(*lists) for i in turn if i))

    def begin(self):
        return self.named or self.starts

    def effects(self, out, start):
        """What others do for this character, by what the effect changes: the same lines as in v7."""
        data = self.graph.nodes[start]
        if data["kind"] != "char":
            return
        for other in self.facts.chars:
            for line in self.facts.lines(other, 6, [data["name"]]) if other != data["name"] else ():
                text = f"{data['name']}: " + HELP[line["kind"]].format(what=line["element"] or "everyone's")
                out[text] = list(dict.fromkeys([*out.get(text, []), *line["ids"]]))

    def put(self, out, text, ids):
        if ids:
            out[text] = list(dict.fromkeys([*out.get(text, []), *ids]))
