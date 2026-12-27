"""v11: whatever the question names gets a place first.

Pengenal nama recognises the names of everything in the graph alike. Pembagi ruang gives the named things' own pages a place first, then their
parts closest to the question up to half the room, and leaves the rest to v9's order. Nothing here names a relation, a kind of node or a question.
"""
import re
import unicodedata
from itertools import zip_longest

from .cards import Cards
from .paths import Paths
from .routes import pool


def plain(text):
    """The words of a name or a question, without capitals, accents or a possessive 's."""
    text = "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))
    return re.findall(r"[^\W_]+", re.sub(r"['’]s\b", " s", text))


class Named(Paths):
    half = 0.5

    def __init__(self, facts, encoder, question, **options):
        super().__init__(facts, encoder, question, **options)
        self.by_v9 = list(self.named)
        whole, lines = self.count, self.index.__dict__.setdefault("line_tokens", {})

        def by_line(text):
            for line in text.split("\n"):
                if line not in lines:
                    lines[line] = whole(line)
            return sum(lines[line] for line in text.split("\n"))
        self.count, self.count_whole = by_line, whole
        spoken = self.recognise(plain(question))
        asked = f" {' '.join(plain(question))} "
        whole_name = lambda n: " ".join(self.short(plain(self.graph.nodes[n]["name"])))
        stay = [n for n in self.named if n not in spoken and f" {whole_name(n)} " not in asked]
        self.said = list(dict.fromkeys(spoken))
        self.named = list(dict.fromkeys([*(self.thing(n) for n in self.said), *stay]))
        self.starts = [*self.named, *(n for n in self.starts if n not in self.named and n not in self.dropped(stay))]

    def dropped(self, stay):
        """What v9 took for a name although it is only a piece of a longer one."""
        return set(self.by_v9) - set(self.named) - set(stay)

    @staticmethod
    def short(words):
        return words[1:] if len(words) > 1 and words[0] == "the" else words

    def page(self, node):
        record = self.index.parents.get(self.graph.nodes[node].get("id"))
        return list(record.child_ids) if record else []

    def thing(self, node):
        """What this node belongs to, as long as that has a page of its own: a skill's character, a set piece's set."""
        while (up := self.whole(node)) is not None and self.page(up):
            node = up
        return node

    def names_known(self):
        """{the words of a name: the nodes that carry it}, once per graph. A thing goes before a part of another thing with the same name."""
        shelf = self.index.__dict__.setdefault("graph_name_words", {})
        if not shelf:
            for n, d in self.graph.nodes(data=True):
                words = tuple(self.short(plain(d.get("name") or ""))) if d["kind"] not in ("evidence", "effect") else ()
                if words and not all(w.isdigit() for w in words):
                    shelf.setdefault(words, []).append(n)
            for words, nodes in shelf.items():
                things = [n for n in nodes if self.thing(n) == n]
                shelf[words] = things or nodes
        return shelf

    def recognise(self, words):
        """Pengenal nama: every name that stands in these words, the longest one at each place."""
        known, out, at = self.names_known(), [], 0
        longest = max(map(len, known))
        while at < len(words):
            size = next((k for k in range(min(longest, len(words) - at), 0, -1) if tuple(words[at:at + k]) in known), 0)
            if size:
                out += [n for n in known[tuple(words[at:at + size])] if self.page(self.thing(n)) or n in self.by_v9]
            at += size or 1
        return list(dict.fromkeys(out))

    def places(self, maker):
        """Pembagi ruang, the named things' part: their pages, then their parts in turns until half the room is used."""
        pages = list(dict.fromkeys(i for n in [*self.said, *self.named] for i in self.page(n)))
        close = {e.id: float(x) for x, e in self.index.search(self.encoder, self.query, len(self.index.evidence))}
        lists = []
        for node in self.named:
            ids = [i for part in self.pieces(node) if part != node and self.allowed(part) for i in self.page(part)]
            lists.append(sorted(dict.fromkeys(i for i in ids if i not in pages), key=lambda i: (-close.get(i, -1), i)))
        held = list(pages)
        for i in (i for turn in zip_longest(*lists) for i in turn if i):
            if self.count(maker.text([*held, i])) <= self.budget * self.half:
                held.append(i)
        return held


class NamedCards(Cards):
    def __init__(self, finder):
        super().__init__(finder)
        self.named = [n for n in finder.named if finder.page(n)]


def cards_named(finder):
    """The passage ids in the order of the cards, the text for the writer, and what got a place first."""
    maker = NamedCards(finder)
    first = finder.places(maker)
    begun = [e.id for e in finder.select()]
    reached = finder.shares(pool(finder, finder.near()), maker.tie)
    ids = maker.fit(first, list(dict.fromkeys(i for i in [*begun, *reached] if i not in first)), True)
    return ids, maker.text(ids), first
