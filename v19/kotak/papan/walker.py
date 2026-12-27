"""The fact finder: small walks through the graph in Python, steered by FAISS, in place of the planner's loop.

One walk per starting point: every named character or Motive, and the closest passages. Each follows links in both directions,
keeps the passages closest to the question, and gets a fair share of the original's token budget. The question is embedded once
and no model is called. The link rules and the starting evidence are the original's.
"""
import re

from app.graph import neighbors
from app.intent import catalog_names
from app.retrieval import Retrieval

from .fill import names_in

HUBS = ("element", "class", "resonance")
LINKS, BEAM, HITS = 2, 8, 3


class Walker(Retrieval):
    def __init__(self, facts, encoder, question, **options):
        super().__init__(facts.index, encoder, question, **options)
        self.facts, self.encoder, self.fill_in = facts, encoder, True
        named = [facts.chars[n] for n in names_in(question, facts)]
        named += [self.nodes[i] for i in sorted(catalog_names(self.graph, question)[0]) if i in self.nodes]
        words = set(re.findall(r"\w+", question.lower()))
        named += [n for n, d in self.graph.nodes(data=True) if d["kind"] in HUBS and set(re.findall(r"\w+", d["name"].lower())) <= words]
        self.named = list(dict.fromkeys([*self.names, *named]))
        hits = [self.owner(self.nodes[item.record_id]) for _, item in self.hits]
        self.starts = [*self.named, *[n for n in dict.fromkeys(hits) if n not in self.named][:HITS]]

    def owner(self, node):
        """A skill or an upgrade belongs to its character."""
        cid = self.graph.nodes[node].get("character_id")
        return f"char:{cid}" if cid else node

    def links(self, node):
        if self.graph.nodes[node]["kind"] in ("char", "skill", "psyche", "motive"):
            for _, ids, path, _ in self.options(node):
                yield tuple(dict.fromkeys(ids)), path, path.split()[-1]
        for _, ids, path, _, other in self.related(node):
            yield tuple(dict.fromkeys(ids)), path, other

    def helpers(self, start):
        """What others do for this character, from the effects in the graph. The same lines the team board uses."""
        name = self.graph.nodes[start]["name"]
        for other in self.facts.chars:
            if other != name:
                for line in self.facts.lines(other, 6, [name]):
                    if line["kind"] == "damage":
                        yield tuple(line["ids"]), line["text"], self.nodes[self.index.evidence[line["ids"][0]].record_id]

    def around(self, start, encoder):
        """Closeness to the question once the start's own element and class are filled in: "Cinderella's element" also means Ignis."""
        names = [self.graph.nodes[t]["name"] for rel in ("HAS_ELEMENT", "HAS_CLASS") for _, _, t, _ in neighbors(self.graph, start, rel)]
        if not names or not self.fill_in:
            return self.scores
        return {e.id: float(x) for x, e in self.index.search(encoder, f"{self.query} {' '.join(names)}", len(self.index.evidence))}

    def walk(self, start):
        """Evidence groups reached from here: {passages that belong together: (closeness, path)}."""
        found, seen, frontier = {}, {start}, [start]
        scores = self.around(start, self.encoder)
        own = self.index.parents.get(self.graph.nodes[start].get("id"))
        if own:
            found[tuple(own.child_ids)] = (max(scores.get(i, 0) for i in own.child_ids), start)
        for _ in range(LINKS):
            hubs, near = [], []
            for node in frontier:
                for ids, path, other in [*self.links(node), *(self.helpers(node) if node == start and node.startswith("char:") else ())]:
                    score = max((scores.get(i, 0) for i in ids[-1:]), default=0)
                    if ids and self.eligible_group(ids) and score > found.get(ids, (0,))[0]:
                        found[ids] = (score, path)
                    if other in seen or other not in self.graph:
                        continue
                    seen.add(other)
                    has_text = self.graph.nodes[other].get("id") in self.index.parents
                    near.append((score, other)) if has_text else hubs.append(other)
            frontier = hubs + [n for _, n in sorted(near, reverse=True)[:BEAM]]
        return found

    def find(self, several=True):
        """{start: evidence ids}, filled from the walk that has used the least so far."""
        walks = {s: self.walk(s) for s in self.starts}
        if not several:
            merged = {}
            for w in walks.values():
                merged.update({k: v for k, v in w.items() if v[0] > merged.get(k, (0,))[0]})
            walks = {"": merged}
        self.walks = walks
        queue = {s: sorted(w.items(), key=lambda x: -x[1][0]) for s, w in walks.items()}
        self.groups_by_start = {s: [] for s in walks}
        held, used = [], dict.fromkeys(walks, 0)
        for item in self.select():
            owner = self.owner(self.nodes[item.record_id])
            self.groups_by_start[owner if owner in walks else next(iter(walks))].append(item.id)
            held.append(item.id)
        self.begun = list(held)
        cost = lambda ids: self.count("\n\n".join(f"[{i}] {self.index.evidence[i].title}\n{self.index.evidence[i].text}" for i in ids))
        total = cost(held)
        for s, ids in self.groups_by_start.items():
            used[s] = cost(ids)
        while any(queue.values()):
            start = min((s for s in queue if queue[s]), key=used.get)
            ids = [i for i in queue[start].pop(0)[0] if i not in held]
            extra = cost(ids) + 2 if ids else 0
            if ids and total + extra <= self.budget:
                held += ids
                self.groups_by_start[start] += ids
                used[start] += extra
                total += extra
        self.used_tokens = total
        return self.groups_by_start
