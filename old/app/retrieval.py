import re
from collections import defaultdict
from time import perf_counter

from requests import RequestException

from .activity import emit
from .graph import character_ids, neighbors
from .objectives import Objectives, coverage
from .planner import Decision

MIN_ACTIONS = 3
MAX_ACTIONS = 12


def render(items):
    return "\n\n".join(f"[{e.id}] {e.title}\n{e.text}" for e in items)


def requested_levels(query, graph, names):
    levels = {}
    if len(names) == 1:
        matches = re.findall(r"\bP([0-6])\b", query, re.I)
        if matches:
            levels[graph.nodes[names[0]]["id"]] = set(map(int, matches))
        return levels
    for node in names:
        name = graph.nodes[node]["name"]
        aliases = re.escape(name)
        if name.endswith(" II"):
            aliases = re.escape(name[:-3]) + r"(?: (?:II|2))?"
        match = re.search(rf"\bP([0-6])\s+(?:{aliases})\b", query, re.I)
        if match is None:
            match = re.search(rf"\b(?:{aliases})(?:['\u2019]s)?\s+P([0-6])\b", query, re.I)
        if match:
            levels[graph.nodes[node]["id"]] = {int(match[1])}
    return levels


def progression(query, graph, names):
    return {key: max(values) for key, values in requested_levels(query, graph, names).items()}


def pull_question(query):
    return bool(re.search(
        r"\b(?:should i (?:get|pull|roll|summon)|worth (?:pulling|getting)|haruskah|"
        r"perlukah|mending (?:ambil|pull)|apakah .{0,40}(?:pull|layak))\b", query, re.I
    )) and not re.search(r"\b(?:motive|mystery|weapon)\b", query, re.I)


class Retrieval:
    def __init__(self, index, model, query, *, top_k=10, budget=2048, count_tokens=None, levels=None):
        if not 1 <= top_k <= 10 or budget < 1:
            raise ValueError("Gunakan 1–10 kandidat dan anggaran positif")
        self.start = perf_counter()
        self.index, self.graph, self.query = index, index.graph, query
        self.budget = budget
        self.count = count_tokens or (lambda text: len(model.tokenizer.encode(
            text, add_special_tokens=False).ids))
        self.names = character_ids(self.graph, query)
        self.pull = bool(self.names) and pull_question(query)
        self.support_only = len(self.names) == 1 and bool(re.search(
            r"\b(who|siapa|teammates?|pendukung)\b", query, re.I)) and bool(re.search(
            r"\b(boost\w*|support\w*|strengthen\w*|buff\w*|syner\w*|memperkuat|meningkatkan|sinergi|pendukung)\b",
            query, re.I))
        self.levels = {**(levels or {}), **progression(query, self.graph, self.names)}
        psyche = self.graph.graph["psyche"]
        self.psyche = dict(meaning=psyche["meaning"], ranks={
            cid: dict(rank=f"P{rank}", **psyche["ranks"][f"P{rank}"])
            for cid, rank in self.levels.items() if "char:" + cid in self.names
        })
        match = re.search(r"\b([1-5])[\s-]*(?:\*|★|stars?|bintang)|bintang\s*([1-5])", query, re.I)
        self.rarity = int(match[1] or match[2]) if match else None
        if not match:
            stars = ["one", "two", "three", "four", "five"]
            word = re.search(r"\b(one|two|three|four|five)[ -]stars?\b", query.lower())
            if word:
                self.rarity = stars.index(word[1]) + 1
        self.gear = bool(self.rarity or re.search(r"\b(motives?|myster(?:y|ies)|weapons?|gear|equipment)\b", query, re.I))
        self.nodes = {n["id"]: k for k, n in self.graph.nodes(data=True)
                      if n.get("id") in index.parents and n["kind"] != "evidence"}
        self.events = [n for n, d in self.graph.nodes(data=True) if d["kind"] == "event"]
        self.frontier = {}
        self.by_kind = defaultdict(list)
        self.hits, self.scores = [], {}
        seen = set()
        for score, item in index.search(model, query, len(index.evidence)):
            node = self.nodes[item.record_id]
            data = self.graph.nodes[node]
            kind = data["kind"]
            self.scores[item.id] = float(score)
            if node not in self.by_kind[kind] and len(self.by_kind[kind]) < 5:
                self.by_kind[kind].append(node)
            group = node.rsplit("-", 1)[0] if kind == "stats" else node
            if len(self.hits) < top_k and group not in seen and self.allowed(node):
                self.hits.append((score, item))
                seen.add(group)
        self.seeds = {}
        self.origins = defaultdict(list)
        self.groups = {}
        self.history = []
        self.used = set()
        self.opened = 0
        self.batch()
        requested = requested_levels(query, self.graph, self.names)
        for node in self.names:
            wanted = requested.get(self.graph.nodes[node]["id"], set())
            for _, _, skill, ids in neighbors(self.graph, node, "HAS_SKILL"):
                name = self.graph.nodes[skill]["name"]
                if name and re.search(r"\b" + re.escape(name) + r"\b", query, re.I):
                    self.add(ids, f"{node} HAS_SKILL {skill}", 8)
                    self.seeds.setdefault(skill, None)
            for _, _, child, ids in neighbors(self.graph, node, "HAS_PSYCHE"):
                if wanted and self.graph.nodes[child]["level"] <= max(wanted):
                    self.add(ids, f"{node} HAS_PSYCHE {child}", 7)
            for _, _, role, proof in neighbors(self.graph, node, "HAS_ROLE"):
                self.add(proof, f"{node} HAS_ROLE {role}", 6)
        if self.pull:
            self.roster_evidence()

    def roster_evidence(self):
        for node in self.names:
            for relation in ("HAS_SKILL", "HAS_PSYCHE"):
                for _, _, child, ids in neighbors(self.graph, node, relation):
                    if not self.allowed(child):
                        continue
                    data = self.graph.nodes[child]
                    kind = data["id"].split(".")[-1]
                    if relation == "HAS_PSYCHE":
                        if data["level"] != self.levels[data["character_id"]]:
                            continue
                        priority = 5
                    elif kind in ("skill", "passive", "ultimate"):
                        priority = {"skill": 6, "passive": 5, "ultimate": 4}[kind]
                    else:
                        continue
                    self.add(ids, f"{node} {relation} {child}", priority)

    def allowed(self, node):
        data = self.graph.nodes[node]
        if self.pull:
            if data["kind"] in ("motive", "selector"):
                return False
            if "character_id" in data and "char:" + data["character_id"] not in self.names:
                return False
            if data["kind"] == "char":
                return node in self.names
        if data["kind"] == "psyche":
            return data["level"] <= self.levels.get(data["character_id"], 0 if self.pull else 6)
        if data["kind"] == "selector" and self.rarity not in (None, 5):
            return False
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

    def eligible_group(self, ids):
        for key in ids:
            node = self.nodes[self.index.evidence[key].record_id]
            data = self.graph.nodes[node]
            if data["kind"] == "motive" and not self.allowed(node):
                return False
            if data["kind"] == "selector" and (self.pull or self.rarity not in (None, 5)):
                return False
        return True

    def add(self, ids, path, priority):
        ids = tuple(dict.fromkeys(ids))
        if not ids or not self.eligible_group(ids):
            return
        for key in ids:
            if path not in self.origins[key]:
                self.origins[key].append(path)
        self.groups[ids] = max(priority, self.groups.get(ids, -1))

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
                for _, _, rule, proof in neighbors(self.graph, role, "GOVERNED_BY"):
                    yield "HAS_CLASS", proof, f"{node} HAS_CLASS {role} GOVERNED_BY {rule}", 6
                for src, _, _, ids in neighbors(self.graph, role, "HAS_CLASS", True, kind="motive"):
                    if self.allowed(src):
                        yield "HAS_CLASS", [data["id"], *ids], f"{node} HAS_CLASS {role} <- {src}", 3
        elif len(self.index.parents[data["id"]].child_ids) > 1:
            yield "PARENT", self.index.parents[data["id"]].child_ids, f"{node} PARENT", 3

        for record in records:
            for _, _, element, ids in neighbors(self.graph, record, "DEALS"):
                for target in (element, "element:general"):
                    if target not in self.graph:
                        continue
                    for other, _, _, support in neighbors(self.graph, target, "BOOSTS_TEAM", True):
                        if not self.allowed(other):
                            continue
                        if self.graph.nodes[other].get("character_id") == self.graph.nodes[record].get("character_id"):
                            continue
                        path = f"{record} DEALS {element} <- BOOSTS_TEAM {other}"
                        if target != element:
                            path = f"{record} DEALS {element} (umum) {target} <- BOOSTS_TEAM {other}"
                        yield "DEALS>BOOSTS", [*ids, *support], path, 3 if target == element else 2

    def related(self, node):
        """Expose both edge directions, including neighbors reached in earlier steps."""
        g = self.graph
        for reverse in (False, True):
            for src, rel, dst, ids in neighbors(g, node, incoming=reverse):
                other = src if reverse else dst
                if rel == "SUPPORTED_BY" or not self.allowed(other):
                    continue
                action = ("IN_" if reverse else "") + rel
                edge = f"{src} {rel} {dst}"
                target = g.nodes[other].get("id")
                proof = list(ids)
                if target in self.index.parents:
                    proof.extend(self.index.parents[target].child_ids)
                yield action, proof, edge, 5, other

    def event_options(self, event):
        for node in self.names:
            for _, rel, child, proof in neighbors(self.graph, node):
                if rel == "HAS_ROLE" or (rel == "HAS_SKILL" and child.endswith(".passive")):
                    yield proof, f"{node} {rel} {child}", 8, child
        for _, _, pool, ids in neighbors(self.graph, event, "HAS_SELECTOR"):
            yield ids, f"{event} HAS_SELECTOR {pool}", 12, pool
            for _, rel, target, via in neighbors(self.graph, pool):
                if not rel.startswith("ELIGIBLE_"):
                    continue
                path = f"{pool} {rel} {target}"
                rid = self.graph.nodes[target]["id"]
                if rel == "ELIGIBLE_MOTIVE":
                    yield [*via, *self.index.parents[rid].child_ids], path, 11, target
                else:
                    yield [*via, rid], path, 7, target
                    rank = self.levels.get(rid)
                    if rank is not None and rank < 6:
                        for _, _, upgrade, proof in neighbors(self.graph, target, "HAS_PSYCHE"):
                            if self.graph.nodes[upgrade]["level"] == rank + 1:
                                yield [*via, *proof], f"{path} HAS_PSYCHE {upgrade}", 10, upgrade
                    for _, route, child, proof in neighbors(self.graph, target):
                        if route == "HAS_ROLE" or (route == "HAS_SKILL" and child.endswith(".passive")):
                            priority = 10 if route == "HAS_ROLE" else 8
                            yield [*via, *proof], f"{path} {route} {child}", priority, child

    def menu(self):
        options = defaultdict(list)
        self.destinations = defaultdict(set)

        def offer(action, ids, path, priority, other=None):
            if action in self.used or not self.eligible_group(ids):
                return
            options[action].append((ids, path, priority))
            if other:
                self.destinations[action].add(other)

        for node in dict.fromkeys([*self.names, *self.frontier, *self.seeds]):
            if self.graph.nodes[node]["kind"] in {"char","skill","psyche","motive"}:
                for relation, ids, path, priority in self.options(node):
                    if relation == "HAS_CLASS" and not self.gear:
                        continue
                    action = f"expand {node} {relation}"
                    if relation not in ("HAS_SKILL", "HAS_PSYCHE"):
                        offer(action, ids, path, 6 if relation == "HAS_CLASS" else priority, path.split()[-1])
            for rel, ids, path, priority, other in self.related(node):
                if rel == "HAS_CLASS" and self.gear and node.startswith("char:"):
                    self.destinations[f"expand {node} {rel}"].add(other)
                    continue
                offer(f"expand {node} {rel}", ids, path, priority, other)

        for node, data in self.graph.nodes(data=True):
            if data["kind"] == "element" and node not in self.frontier and re.search(r"\b" + re.escape(data["name"]) + r"\b", self.query, re.I):
                for source, _, _, ids in neighbors(self.graph, node, "BOOSTS_TEAM", incoming=True):
                    if self.allowed(source):
                        offer(f"expand {node} IN_BOOSTS_TEAM", ids, f"{source} BOOSTS_TEAM {node}", 6, source)
        if not self.pull and self.rarity in (None, 5):
            for event in self.events:
                for ids, path, priority, other in self.event_options(event):
                    offer(f"rewards {event} ELIGIBLE", ids, path, priority, other)
        for kind in ("banner", "rule", "role", "resonance", "build", "implement", "epiphany", "catalyst", "stats"):
            for node in self.by_kind[kind]:
                rid = self.graph.nodes[node]["id"]
                offer(f"browse {kind} SEARCH", self.index.parents[rid].child_ids, f"FAISS {node}", 5, node)
                if kind == "banner":
                    for _, _, child, proof in neighbors(self.graph, node, "GOVERNED_BY"):
                        offer("browse banner SEARCH", proof, f"{node} GOVERNED_BY {child}", 6, child)
        return {key: entries for key, entries in options.items()
                if self.destinations[key] - self.frontier.keys() - self.seeds.keys()
                or any(self.groups.get(tuple(dict.fromkeys(ids)), -1) < priority
                       for ids, _, priority in entries)}

    def select(self):
        selected = set()
        remaining = set(self.groups)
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
        items = self.select()
        targets, notes = [], []
        objectives = Objectives([], {}, {}, set())
        progress = []
        for step in range(MAX_ACTIONS):
            options = self.menu()
            actions = list(options)
            if self.opened < len(self.hits):
                actions.append("next_batch")
            if not actions:
                reason = "exhausted"
                break
            pending = {a for row in progress for a in row["pending"]}
            actions.sort(key=lambda a: a not in pending)
            if step >= getattr(planner, "minimum_actions", MIN_ACTIONS) and not pending.intersection(actions):
                actions.append("stop")
            state = dict(query=self.query, entities=self.names, actions=actions, psyche=self.psyche,
                         remaining_steps=MAX_ACTIONS-step, remaining_tokens=self.budget-self.count(render(items)),
                         selected_ids=[e.id for e in items],
                         opened={e.id: e.title for _, e in self.hits[:self.opened]
                                 if self.allowed(self.nodes[e.record_id])},
                         evidence={e.id: e.passage for e in items}, search_targets=targets, evidence_notes=notes,
                         objective_progress=[{k: v for k, v in row.items() if k not in ("retained", "missing")}
                                             for row in progress],
                         previous=[h["action"] for h in self.history])
            try:
                emit("Plan", f"Choosing search action {step + 1}")
                decision = planner.decide(state)
                if isinstance(decision, Decision):
                    action, actions = decision.action, decision.options
                    targets, notes = decision.search_targets, decision.evidence_notes
                    if step == 0:
                        objectives = Objectives(decision.objectives, options, self.index.evidence, state["selected_ids"])
                else:
                    action = decision
            except RequestException as exc:
                reason = "service_error"
                self.history.append(dict(action=None, error=type(exc).__name__))
                break
            except ValueError as exc:
                reason = "invalid_response"
                self.history.append(dict(action=None, error=str(exc)))
                break
            emit("Retrieve", f"Graph search action {step + 1}: {action}")
            self.history.append(dict(action=action, options=actions, visible=list(state["evidence"]),
                                     search_targets=targets, evidence_notes=notes,
                                     objectives=progress, objective_coverage=coverage(progress),
                                     before=state["selected_ids"], added=[], displaced=[],
                                     tokens_before=self.budget-state["remaining_tokens"],
                                     tokens=self.budget-state["remaining_tokens"]))
            if not isinstance(action, str) or action not in actions:
                reason = "invalid_action"
                break
            if action == "stop":
                reason = "stop"
                break
            if action == "next_batch":
                self.batch()
            else:
                entries = options[action]
                for target in sorted(self.destinations[action]):
                    if target in self.graph:
                        self.frontier[target] = None
                focused = self.support_only and action == f"expand {self.names[0]} DEALS>BOOSTS"
                if focused:
                    def order(entry):
                        ids, path, priority = entry
                        donor = path.split()[-1]
                        return (-priority, not donor.startswith("skill:"),
                                sum(len(self.index.evidence[k].text) for k in ids), donor)

                    donors = {}
                    for entry in sorted(entries, key=order):
                        donors.setdefault(entry[1].split()[-1], entry)
                    exhaustive = any(row["required"] in ("all", "per_candidate") and action in row["scopes"]
                                     for row in objectives.goals)
                    entries = list(donors.values()) if exhaustive else list(donors.values())[:4]
                    if any(self.count(render([self.index.evidence[k] for k in ids])) <= self.budget
                           for ids, _, _ in entries):
                        entries = [(ids, path, priority + 5) for ids, path, priority in entries]
                for args in entries:
                    self.add(*args)
            self.used.add(action)
            before = {e.id for e in items}
            items = self.select()
            after = {e.id for e in items}
            notes = [note for note in notes if note["source"] in after]
            progress = objectives.report(items, self.used)
            self.history[-1].update(added=sorted(after-before), displaced=sorted(before-after),
                                    objectives=progress, objective_coverage=coverage(progress),
                                    tokens=self.count(render(items)))
        return self.result(items, reason, notes, progress)

    def result(self, items, reason="recipe", notes=None, progress=None):
        notes, progress = notes or [], progress or []
        text = render(items)
        return dict(query=self.query, entities=self.names, levels=self.levels, rarity=self.rarity,
                    opened=[item.id for _, item in self.hits[:self.opened]],
                    actions=self.history, evidence_notes=notes, reason=reason, tokens=self.count(text), budget=self.budget,
                    objectives=progress, objective_coverage=coverage(progress),
                    partial=reason not in {"stop", "exhausted", "recipe"} or not items or bool(self.index.extraction["pending"])
                            or any(row["status"] != "complete" for row in progress),
                    candidates=dict(self.origins), scores=self.scores,
                    elapsed_ms=round(1000*(perf_counter()-self.start)),
                    evidence=[dict(id=e.id, text=e.text, title=e.title, source=e.source,
                                   paths=self.origins[e.id]) for e in items], context=text)
