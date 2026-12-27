"""v17: Python shortens. A passage whose effects are in the graph becomes one fact line made from the graph's fields.

Other passages keep their text without spoken lines and character stories. Nothing here names a question, a character or a rule of the game.
"""
import re
from collections import defaultdict

from .cards import INTRO
from .named import NamedCards

GETS = {"self": "the user", "whole team": "the whole team", "teammates except self": "the other teammates", "one teammate": "one teammate", "enemies": "enemies"}


def ranks(finder, question):
    """{character: rank} from the question. A rank that stands beside no name holds for every named character without one."""
    known = dict(finder.levels)
    said = {int(x) for x in re.findall(r"\bP([0-6])\b", question, re.I)}
    loose = said - set(known.values())
    if len(loose) == 1:
        for node in finder.named:
            data = finder.graph.nodes[node]
            if data["kind"] == "char":
                known.setdefault(data["id"], next(iter(loose)))
    return known


class ShortCards(NamedCards):
    def __init__(self, finder, question):
        super().__init__(finder)
        self.ranks = ranks(finder, question)
        shelf = finder.index.__dict__.setdefault("effects_by_passage", {})
        if not shelf:
            found = defaultdict(list)
            for part, effect, data in self.graph.edges(data=True):
                if data["relation"] == "HAS_EFFECT":
                    for i in data["evidence"]:
                        found[i].append((part, self.graph.nodes[effect]))
            shelf.update(found)
        self.known = shelf

    def keep(self, ids):
        """Without the upgrades beyond the next copy, for a character whose rank the question gives."""
        out = []
        for i in ids:
            node = self.finder.nodes[self.evidence[i].record_id]
            data = self.graph.nodes[node]
            rank = self.ranks.get(data.get("character_id")) if data["kind"] == "psyche" else None
            if rank is None or data["level"] <= rank + 1:
                out.append(i)
        return out

    def locked(self, key):
        data = self.graph.nodes[self.finder.nodes[self.evidence[key].record_id]]
        rank = self.ranks.get(data.get("character_id")) if data["kind"] == "psyche" else None
        return f"NOT ACTIVE, the player has P{rank}. " if rank is not None and data["level"] > rank else ""

    def fact(self, part, d):
        element = d["element"].strip()
        what = f"{element} {d['changes']}" if element and element.lower() not in d["changes"].lower() else d["changes"]
        amount = d["amount"].strip()
        line = f"{GETS[d['receiver']]}: {what} {d['direction']}" + (f" {amount}" if amount else "")
        if "/" in amount and self.graph.nodes[part]["kind"] == "motive":
            line += " (Attunement 1/2/3/4/5)"
        trigger = d["trigger"].strip()
        line += f", trigger: {trigger}" if trigger else ", always"
        line += f", lasts {d['duration'].strip()}" if d["duration"].strip() else ""
        line += f", stacks: {d['stacks'].strip()}" if d["stacks"].strip() else ""
        return line

    def body(self, key):
        """The fact line, or the passage's own text without what is only there to set the mood."""
        rows = self.known.get(key)
        if rows:
            need = f" Works only on a {self.graph.nodes[rows[0][0]]['character_class']}." if self.graph.nodes[rows[0][0]]["kind"] == "motive" else ""
            return self.locked(key) + "; ".join(self.fact(part, d) for part, d in rows) + "." + need
        if self.kind(self.finder.nodes[self.evidence[key].record_id]) == "char":
            return ""
        return self.locked(key) + re.sub(r'\s*"[^"]{15,}"\s*$', "", self.evidence[key].text.strip())

    def card(self, node, ids):
        head = f"CARD {self.label(node)}" + (" (named in the question)" if node in self.named else "")
        own = lambda i: self.finder.nodes[self.evidence[i].record_id] == node and i in self.known
        lines = [f"[{i}] " + (self.body(i) if own(i) else f"{self.title(i, head)}: {self.body(i)}".rstrip(": ")) for i in ids]
        return "\n".join([head, *(f"> {x}" for x in self.links(node, ids)), *lines])

    def text(self, ids):
        return "\n\n".join([INTRO, *(self.card(node, part) for node, part in self.group(ids).items())])


def shorten(finder, question, ids):
    """The base's passages, shortened: the ids that stay and the text for the writer."""
    maker = ShortCards(finder, question)
    kept = [i for part in maker.group(maker.keep(ids)).values() for i in part]
    return kept, maker.text(kept)
