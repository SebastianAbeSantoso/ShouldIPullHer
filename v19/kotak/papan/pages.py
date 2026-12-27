"""v18 with the base's step put back: the own page of everything the question names goes in first, then the best-scoring passages.

Chosen after seeing v18's scores on the 31 used questions. Nothing here names a question, a character or a word to look for.
"""
from .rank import ROOM, Ranked


class Paged(Ranked):
    def best(self, scores, room=ROOM):
        """The named things' own pages, then by score, as long as they fit with their cards."""
        first = [i for n in self.maker.named for i in self.finder.page(n)]
        held, used = [], 0
        for i in [*dict.fromkeys(first), *sorted((i for i in scores if i not in first), key=lambda i: (-scores[i], i))]:
            if used + self.finder.count(self.evidence[i].text) <= room:
                size = self.finder.count(self.maker.text([*held, i]))
                if size <= room:
                    held, used = [*held, i], size
        return [i for part in self.maker.group(held).values() for i in part]
