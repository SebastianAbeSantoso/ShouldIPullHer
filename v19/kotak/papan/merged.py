"""v19: one path for every question. v9's passages fill half the room, then the named things' own pages, then v18's best-scoring passages.

Joins parts that exist. Nothing here looks at what kind of question it is, or names a question, a character or a word to look for.
"""
from .cards import Cards
from .paths import Paths
from .rank import Ranked
from .routes import pool

ROOM = 2048
HALF = 0.5


class Merged(Ranked):
    def __init__(self, facts, encoder, question):
        super().__init__(facts, encoder, question)
        self.v9 = Paths(facts, encoder, question)

    def first(self):
        """v9's passages in v9's own order: what plain search finds, then each route's closest in turn."""
        f = self.v9
        return list(dict.fromkeys([*(e.id for e in f.select()), *f.shares(pool(f, f.near()), Cards(f).tie)]))

    def fill(self, held, ids, room):
        """Adds what still fits with its card, in this order."""
        held = list(held)
        for i in ids:
            if i not in held and self.finder.count("\n\n".join(self.evidence[x].text for x in [*held, i])) <= room and self.finder.count(self.maker.text([*held, i])) <= room:
                held.append(i)
        return held

    def steps(self, scores, room=ROOM):
        """The passages after each of the three steps. scores: v18's scores for v18's pool."""
        one = self.fill([], self.first(), room * HALF)
        two = self.fill(one, [i for n in self.maker.named for i in self.finder.page(n)], room)
        return one, two, self.fill(two, sorted(scores, key=lambda i: (-scores[i], i)), room)

    def best(self, scores, room=ROOM):
        return [i for part in self.maker.group(self.steps(scores, room)[-1]).values() for i in part]
