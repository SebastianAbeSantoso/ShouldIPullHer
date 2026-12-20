import re
from collections import defaultdict
from time import perf_counter

from requests import RequestException

from .graph import character_ids, neighbors


def render(items):
    return "\n\n".join(f"[{e.id}] {e.title}\n{e.text}" for e in items)


def progression(query, graph, names):
    levels = {}
    for node in names:
        name = graph.nodes[node]["name"]
        aliases = "|".join(map(re.escape, (name, name.removesuffix(" II"))))
        match = re.search(rf"\b(?:{aliases})\s+P([0-6])\b", query, re.I)
        if match is None:
            match = re.search(rf"\bP([0-6])\s+(?:{aliases})\b", query, re.I)
        if match:
            levels[graph.nodes[node]["id"]] = int(match[1])
    return levels


class Retrieval:
    def __init__(self, index, model, query, *, top_k=10, budget=2048, count_tokens=None):
        if not 1 <= top_k <= 10 or budget < 1:
            raise ValueError("Gunakan 1–10 kandidat dan anggaran positif")
        self.start = perf_counter()
        self.index, self.graph, self.query = index, index.graph, query
        self.budget = budget
        self.count = count_tokens or (lambda text: len(model.tokenizer.encode(
            text, add_special_tokens=False).ids))
        self.names = character_ids(self.graph, query)
        self.names.sort(key=lambda n: query.lower().find(
            self.graph.nodes[n]["name"].removesuffix(" II").lower()))
        self.levels = progression(query, self.graph, self.names)
        match = re.search(r"([1-5])\s*(?:\*|★|stars?|bintang)|bintang\s*([1-5])", query, re.I)
        self.rarity = int(match[1] or match[2]) if match else None
        self.nodes = {n["id"]: k for k, n in self.graph.nodes(data=True)
                      if n["kind"] in {"char", "skill", "psyche", "motive"}}
        self.hits = index.search(model, query, top_k)
        self.scores = {}
        self.seeds = {}
        self.origins = defaultdict(list)
        self.groups = {}
        self.history = []
        self.used = set()
        self.opened = 0
        self.batch()

    def allowed(self, node):
        data = self.graph.nodes[node]
        if data["kind"] == "psyche":
            return data["level"] <= self.levels.get(data["character_id"], 6)
        if data["kind"] == "motive" and self.rarity:
            return data["rarity"] == self.rarity
        return True

    def batch(self):
        end = min(self.opened + 5, len(self.hits))
        for score, item in self.hits[self.opened:end]:
            self.scores[item.id] = score
            node = self.nodes[item.record_id]
            if self.allowed(node):
                self.seeds.setdefault(node, None)
                self.add((item.id,), "FAISS", 0)
        self.opened = end

    def add(self, ids, path, priority):
        ids = tuple(dict.fromkeys(ids))
        if not ids:
            return
        for key in ids:
            if path not in self.origins[key]:
                self.origins[key].append(path)
        self.groups[ids] = max(priority, self.groups.get(ids, -1))

    def effects(self, node):
        for _, _, effect, ids in neighbors(self.graph, node, "HAS_EFFECT"):
            yield effect, self.graph.nodes[effect], ids

    def options(self, node):
        data = self.graph.nodes[node]
        records = [node]
        if data["kind"] == "char":
            records = []
            for relation in ("HAS_SKILL", "HAS_PSYCHE"):
                for _, _, child, ids in neighbors(self.graph, node, relation):
                    if self.allowed(child):
                        records.append(child)
                        yield relation, ids, f"{node} {relation} {child}", 2
            for _, _, role, _ in neighbors(self.graph, node, "HAS_CLASS"):
                for src, _, _, ids in neighbors(self.graph, role, "HAS_CLASS", True, kind="motive"):
                    if self.allowed(src):
                        yield "HAS_CLASS", [data["id"], *ids], f"{node} HAS_CLASS {role} <- {src}", 3
        elif len(self.index.parents[data["id"]].child_ids) > 1:
            yield "PARENT", self.index.parents[data["id"]].child_ids, f"{node} PARENT", 3

        for record in records:
            for effect, fact, ids in self.effects(record):
                concept = fact["concept"]
                if fact["relation"] == "DEALS":
                    relation, target, action = "BOOSTS", "team", "DEALS>BOOSTS"
                elif concept.startswith("state:"):
                    relation, target, action = None, None, "STATE"
                    yield action, ids, f"{record} {effect} {concept}", 2
                else:
                    continue
                for other, rel, _, support in neighbors(self.graph, concept, relation, True,
                                                        kind="effect", target=target):
                    source = self.nodes[self.graph.nodes[other]["record_id"]]
                    if other == effect or not self.allowed(source):
                        continue
                    if action == "STATE" and rel == fact["relation"]:
                        continue
                    path = f"{record} {effect} {fact['relation']} {concept} <- {rel} {other}"
                    yield action, [*ids, *support], path, 3

    def menu(self):
        options = defaultdict(list)
        for node in dict.fromkeys([*self.names, *self.seeds]):
            for relation, ids, path, priority in self.options(node):
                action = f"expand {node} {relation}"
                if action not in self.used:
                    options[action].append((ids, path, priority))
        return {key: entries for key, entries in options.items()
                if any(self.groups.get(tuple(dict.fromkeys(ids)), -1) < priority
                       for ids, _, priority in entries)}

    def select(self):
        selected = set()
        remaining = set(self.groups)
        if self.used - {"next_batch"}:
            remaining = {group for group in remaining if self.groups[group]}
        owners = set()
        words = set(re.findall(r"\w{3,}", self.query.lower()))
        rank = {self.graph.nodes[n]["id"]: i for i, n in enumerate(self.names)}

        def owner(key):
            record = self.index.evidence[key].record_id
            return self.graph.nodes[self.nodes[record]].get("character_id", record)

        def ordered(keys):
            return sorted((self.index.evidence[k] for k in keys),
                          key=lambda e: (rank.get(owner(e.id), len(rank)), e.record_id, e.start))

        def cost_for(group):
            return self.count(render(ordered(group)))
        costs = {}
        while remaining:
            choices = []
            for group in remaining:
                extra = [k for k in group if k not in selected]
                if not extra:
                    continue
                new = tuple(extra)
                if new not in costs:
                    costs[new] = cost_for(new)
                cost = costs[new]
                priority = self.groups[group]
                coverage = len(({owner(k) for k in extra} & rank.keys()) - owners)
                similarity = max((self.scores.get(k, -1) for k in extra), default=-1)
                overlap = len(words & set(re.findall(r"\w+", " ".join(
                    self.index.evidence[k].passage.lower() for k in extra))))
                relevance = (1 + overlap) / max(cost, 1) if priority else 0
                choices.append((-priority, -coverage, -relevance, -similarity, cost, group))
            if not choices:
                break
            best = min(choices)[-1]
            remaining.remove(best)
            if cost_for(selected.union(best)) > self.budget:
                continue
            selected.update(best)
            owners.update(owner(key) for key in best)
        return ordered(selected)

    def run(self, planner):
        reason = "limit"
        for step in range(5):
            options = self.menu()
            actions = [*options, "stop"]
            if self.opened < len(self.hits):
                actions.append("next_batch")
            items = self.select()
            state = dict(query=self.query, entities=self.names, actions=actions,
                         remaining_steps=5-step, remaining_tokens=self.budget-self.count(render(items)),
                         opened={e.id: e.title for _, e in self.hits[:self.opened]
                                 if self.allowed(self.nodes[e.record_id])},
                         evidence={e.id: e.title + " | " + e.text[:110] for e in items[:10]},
                         previous=[h["action"] for h in self.history])
            try:
                action = planner.decide(state)
            except RequestException as exc:
                reason = "service_error"
                self.history.append(dict(action=None, error=type(exc).__name__))
                break
            except ValueError as exc:
                reason = "invalid_response"
                self.history.append(dict(action=None, error=str(exc)))
                break
            self.history.append(dict(action=action, options=actions, visible=list(state["evidence"])))
            if not isinstance(action, str) or action not in actions:
                reason = "invalid_action"
                break
            if action == "stop":
                reason = "stop"
                break
            if action == "next_batch":
                self.batch()
            else:
                for args in options[action]:
                    self.add(*args)
            self.used.add(action)
        items = self.select()
        text = render(items)
        return dict(query=self.query, entities=self.names, levels=self.levels, rarity=self.rarity,
                    opened=[item.id for _, item in self.hits[:self.opened]],
                    actions=self.history, reason=reason, tokens=self.count(text), budget=self.budget,
                    partial=reason != "stop" or not items or bool(self.index.extraction["pending"]),
                    candidates=dict(self.origins), scores=self.scores,
                    elapsed_ms=round(1000*(perf_counter()-self.start)),
                    evidence=[dict(id=e.id, text=e.text, title=e.title, source=e.source,
                                   paths=self.origins[e.id]) for e in items], context=text)
