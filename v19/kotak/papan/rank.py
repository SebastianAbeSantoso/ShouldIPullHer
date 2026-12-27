"""v18: the graph brings everything it links to the question, a small cross-encoder scores it, and the best 1,200 tokens go to the writer.

All routes are walked, not the best five, and every game rule and banner page is a candidate too, chosen by its kind in the graph.
The scorer reads the question beside one passage and the graph's lines for it. Nothing here names a question, a character or a word to look for.
"""
from .cards import one
from .named import Named, NamedCards

ROOM = 1200
ALWAYS = ("rule", "banner")


class RankCards(NamedCards):
    """The same cards, with a line for a game rule that hangs on an element, as there already is for a class or a role."""
    def links(self, node, ids):
        out = super().links(node, ids)
        for start in self.named:
            for hub in one(self.graph, start, "HAS_ELEMENT"):
                if node in one(self.graph, hub, "HAS_RULE"):
                    out[f"A game rule for {self.name(start)}'s element."] = ids
        return out


class Ranked:
    def __init__(self, facts, encoder, question):
        self.finder = Named(facts, encoder, question)
        self.maker = RankCards(self.finder)
        self.evidence, self.question = facts.index.evidence, question

    def kind(self, key):
        return self.maker.kind(self.finder.nodes[self.evidence[key].record_id])

    def pool(self):
        """Everything the graph links to the question, the pages closest to it, and what holds for everyone."""
        f = self.finder
        found = f.routes()
        own = [i for n in [*f.said, *f.named] for part in f.pieces(n) for i in f.page(part)]
        return list(dict.fromkeys([*own, *(e.id for e in f.select()), *(i for ids in found.values() for i in ids), *(i for i in self.evidence if self.kind(i) in ALWAYS)]))

    def reads(self, key, link=True):
        """What the scorer reads beside the question."""
        e, m, node = self.evidence[key], self.maker, self.maker.owner(key)
        head = f"{e.title}\n{e.text}"
        if not link:
            return head
        exact, wide = m.effects(node, [key])
        return "\n".join([m.label(node), *m.links(node, [key]), *exact, *wide, head])

    def best(self, scores, room=ROOM):
        """The passages for the writer: each named thing's best one first, then by score, as long as they fit with their cards."""
        ids = sorted(scores, key=lambda i: (-scores[i], i))
        first = [next((i for i in ids if self.maker.owner(i) == n), None) for n in self.maker.named]
        held, used = [], 0
        for i in [*(i for i in dict.fromkeys(first) if i), *(i for i in ids if i not in first)]:
            if used + self.finder.count(self.evidence[i].text) <= room:
                size = self.finder.count(self.maker.text([*held, i]))
                if size <= room:
                    held, used = [*held, i], size
        return [i for part in self.maker.group(held).values() for i in part]

    def text(self, ids):
        return self.maker.text(ids)
