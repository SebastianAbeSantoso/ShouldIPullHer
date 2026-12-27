"""Context cards: what the walker found, grouped by character or item, with each group's connection to the question on top.

Every connection line is read from the graph: a link, or an effect with who receives it, what it changes and for which element.
The player's words are used only to know who or what the question names, which the walker already worked out. No model is called.
"""
import re
from collections import defaultdict

from app.effect_search import ELEMENTS, REACHES
from app.graph import neighbors

INTRO = "Passages are grouped in cards. A line that starts with > says how the card connects to what the question names, taken from the game's data."
OF_CHAR = ("HAS_BUILD", "HAS_ROLE", "HAS_STATS")
PLACE = {1: "first", 2: "second", 3: "third"}
SUGGESTS = {"SUGGESTS_IMPLEMENT": "Implement set", "SUGGESTS_EPIPHANY": "Epiphany", "SUGGESTS_CATALYST": "Catalyst"}
WHO = {"whole team": "the whole team", "teammates except self": "the other teammates", "one teammate": "one teammate", "enemies": "enemies"}


def one(graph, node, relation, incoming=False):
    return [src if incoming else dst for src, _, dst, _ in neighbors(graph, node, relation, incoming=incoming)]


class Cards:
    def __init__(self, finder):
        self.finder, self.facts, self.graph, self.evidence = finder, finder.facts, finder.graph, finder.index.evidence
        kinds = defaultdict(list)
        for node in finder.named:
            kinds[self.kind(node)].append(node)
        self.chars, self.motives = kinds["char"], kinds["motive"]
        self.named = [*self.chars, *self.motives]

    def kind(self, node):
        return self.graph.nodes[node]["kind"]

    def name(self, node):
        return self.finder.name(node)

    def owner(self, key):
        """The character or item that a passage belongs to. A build, a role and the stats belong to their character."""
        node = self.finder.owner(self.finder.nodes[self.evidence[key].record_id])
        for relation in OF_CHAR:
            for char in one(self.graph, node, relation, incoming=True):
                return char
        return node

    def group(self, ids):
        groups = defaultdict(list)
        for i in ids:
            groups[self.owner(i)].append(i)
        return dict(sorted(groups.items(), key=lambda x: x[0] not in self.named))

    def of(self, node, relation):
        return next(iter(one(self.graph, node, relation)), None)

    def label(self, node):
        """Who or what this is, in one line."""
        data = self.graph.nodes[node]
        if data["kind"] == "char":
            return f"{data['name']}: {data['attribute']} element, {data['character_class']} class, {self.facts.style[data['name']]}, {data['rarity']}-star"
        if data["kind"] == "motive":
            return f"{data['name']}: {data['rarity']}-star Motive for the {data['character_class']} class"
        return f"{data['name']}: {data['kind']}"

    def source(self, part):
        data = self.graph.nodes[part]
        return f"at P{data['level']}" if data["kind"] == "psyche" else "its skill" if data["kind"] == "motive" else f"{data['skill_kind']}, no upgrade needed"

    def change(self, d):
        """What an effect does to whoever it reaches, from the effect's fields. The exact CRIT stat is taken from its sentence."""
        what, element, up = d["changes"], d["element"].strip(), d["direction"] != "down"
        crit = re.search(r"(?:Resonance )?CRIT(?: DMG| Rate| Multiplier)?", " ".join(d["quotes"]))
        what = crit[0] if what == "CRIT" and crit else f"{element} {what}" if element and element.lower() not in what.lower() else what
        if d["receiver"] == "enemies":
            return f"makes enemies take more {what.removesuffix(' taken')}" if up else f"lowers the {what} of enemies"
        if what.split()[-1] in ("resistance", "DEF") and not up:
            return f"lets {WHO[d['receiver']]} ignore part of the enemies' {what}"
        return f"{'gives' if up else 'lowers for'} {WHO[d['receiver']]} {'more ' if up else ''}{what}"

    def effects(self, node, ids):
        """({line: passages} for effects on an element that a named character deals, the same for effects that reach everyone)."""
        parts = [n for r in ("HAS_SKILL", "HAS_PSYCHE") for n in one(self.graph, node, r)] if self.kind(node) == "char" else [node]
        others = [self.name(n) for n in self.chars if n != node]
        exact, wide = {}, {}
        for part in parts:
            for _, _, effect, proof in neighbors(self.graph, part, "HAS_EFFECT"):
                d = self.graph.nodes[effect]
                held = [i for i in proof if i in ids]
                helped = self.facts.helped(d["element"], others) if d["receiver"] in REACHES and held else []
                if not helped:
                    continue
                element, amount = d["element"].strip(), f"{d['amount']}, " if d.get("amount") else ""
                if element.lower() in ELEMENTS:
                    exact.setdefault(f"{self.change(d)} ({amount}{self.source(part)}), and {' and '.join(helped)} deal{'s' * (len(helped) == 1)} {element}.", held)
                else:
                    wide.setdefault(self.change(d), []).append((f"{amount}{self.source(part)}", held))
        lines = {f"{change} ({'; '.join(x for x, _ in rows)}).": [i for _, held in rows for i in held] for change, rows in wide.items()}
        up = lambda found: {k[0].upper() + k[1:]: v for k, v in found.items()}
        return up(exact), up(lines)

    def links(self, node, ids):
        """{line: passages} for the links between this card and what the question names, at most two links long."""
        out, kind, name = {}, self.kind(node), self.name(node)
        for start in self.named:
            if start == node:
                continue
            who, data = self.name(start), self.graph.nodes[start]
            shared = [self.name(t) + word for r, word in (("HAS_ELEMENT", " element"), ("HAS_CLASS", " class")) for t in one(self.graph, start, r) if t in one(self.graph, node, r)]
            if kind == "char" == data["kind"]:
                if shared:
                    out[f"Shares {' and '.join(shared)} with {who}."] = [i for i in ids if self.evidence[i].record_id == self.graph.nodes[node]["id"]]
            elif {kind, data["kind"]} == {"char", "motive"}:
                char, motive = (node, start) if kind == "char" else (start, node)
                a, b = self.name(char), self.name(motive)
                fits = self.graph.nodes[char]["character_class"] == self.graph.nodes[motive]["character_class"]
                made = any(motive in one(self.graph, x, "SIGNATURE") for x in one(self.graph, char, "HAS_BUILD"))
                line = (f"{b} is the Motive made for {a}." if made else f"{a} can use the skill of {b}: both are {self.graph.nodes[char]['character_class']}." if fits else
                        f"{a} can wear {b}, but its skill stays off: {a} is {self.graph.nodes[char]['character_class']}, not {self.graph.nodes[motive]['character_class']}.")
                out[line] = ids
            for build in one(self.graph, start, "HAS_BUILD"):
                for relation, word in SUGGESTS.items():
                    order = one(self.graph, build, relation)
                    if node in order:
                        out[f"The {PLACE.get(order.index(node) + 1, 'next')} {word} suggested for {who}."] = ids
            for hub in one(self.graph, start, "HAS_ELEMENT"):
                if node in one(self.graph, hub, "HAS_RESONANCE"):
                    out[f"This is what the Resonance of {who}'s element, {self.name(hub)}, does."] = ids
            for hub, word in [(h, "class") for h in one(self.graph, start, "HAS_CLASS")] + [(h, "role") for h in one(self.graph, start, "HAS_ROLE")]:
                if node in one(self.graph, hub, "GOVERNED_BY"):
                    out[f"A game rule for {who}'s {word}."] = ids
        return out

    def card(self, node, ids):
        exact, wide = self.effects(node, ids)
        lines = {**self.links(node, ids), **exact, **wide}
        head = [f"CARD {self.label(node)}" + (" (named in the question)" if node in self.named else "")]
        text = "\n\n".join(f"[{i}] {self.title(i, head[0])}\n{self.evidence[i].text}" for i in ids)
        return "\n".join([*head, *(f"> {x}" for x in lines), text])

    def title(self, key, head):
        """The passage's title without the parts that the card's first line already says."""
        said = set(re.findall(r"\w+", head.lower())) | {"stars"}
        parts = self.evidence[key].title.split(" | ")
        return " | ".join(x for x in parts if not set(re.findall(r"\w+", x.lower())) <= said) or parts[-1]

    def text(self, ids):
        return "\n\n".join([INTRO, *(self.card(node, part) for node, part in self.group(ids).items())])

    def tie(self, key):
        """How close this passage is to what the question names: 0 a link or an effect on its element, 1 an effect that reaches everyone, 2 none."""
        node = self.owner(key)
        if node in self.named:
            return 2
        exact, wide = self.effects(node, [key])
        return 0 if any(key in proof for proof in {**self.links(node, [key]), **exact}.values()) else 1 if wide else 2

    def fit(self, begun, reached, by_route=False):
        """The passages that fit with their cards: the start, then the closest connections (v7) or what each route puts first (v9)."""
        held = []
        for i in [*begun, *(reached if by_route else sorted(reached, key=self.tie))]:
            if self.finder.count(self.text([*held, i])) <= self.finder.budget:
                held.append(i)
        self.finder.tokens = self.finder.count(self.text(held))
        return [i for part in self.group(held).values() for i in part]


def cards(finder, chosen):
    """The passage ids in the order of the cards, and the text for the writer."""
    begun = [e.id for e in finder.select()]
    maker = Cards(finder)
    by_route = getattr(finder, "by_route", False)
    reached = finder.shares(chosen, maker.tie) if by_route else finder.take(chosen, cut=False)[0]
    ids = maker.fit(begun, [i for i in reached if i not in begun], by_route)
    return ids, maker.text(ids)
