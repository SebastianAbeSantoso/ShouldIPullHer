import re
from collections import defaultdict
from dataclasses import asdict

import networkx as nx

from .effects import STACK, clauses, facts, trigger
from .evidence import descriptions
from .schema import Character, Motive, Psyche, Skill


def entity(record):
    kind = {Character: "char", Skill: "skill", Psyche: "psyche", Motive: "motive"}[type(record)]
    return f"{kind}:{record.id}"


def register(graph, record, ids):
    node = entity(record)
    fields = record.model_dump(mode="json", exclude={"profile", "note", "effect", "attunements"})
    if isinstance(record, Skill):
        fields["skill_kind"] = fields.pop("kind")
    graph.add_node(node, kind=node.split(":")[0], **fields)
    for key in ids:
        graph.add_edge(node, "evidence:" + key, relation="SUPPORTED_BY", evidence=[key])

    if isinstance(record, (Character, Motive)):
        role = "class:" + record.character_class.lower()
        graph.add_node(role, kind="class", name=record.character_class)
        graph.add_edge(node, role, relation="HAS_CLASS", evidence=ids)
        if isinstance(record, Character):
            element = "element:" + record.attribute.lower()
            graph.add_node(element, kind="element", name=record.attribute)
            graph.add_edge(node, element, relation="HAS_ELEMENT", evidence=ids)
    else:
        relation = "HAS_SKILL" if isinstance(record, Skill) else "HAS_PSYCHE"
        graph.add_edge("char:" + record.character_id, node, relation=relation, evidence=ids)


def extract(graph, record, body, pieces, review):
    owner = getattr(record, "character_id", record.id)
    previous = ""
    for start, end, sentence in clauses(body):
        clause_start = start
        named = re.match(r"(.+?): Increases ", sentence)
        target = None
        if named:
            target = "unknown"
            if named[1] in previous:
                start = body.rfind(previous, 0, start)
                if "grant all characters in the team" in previous:
                    target = "team"
                elif "to that teammate" in previous:
                    target = "teammate"
                elif "gaining " in previous:
                    target = "self"
        previous = sentence
        ids = [x.id for x in pieces if x.start < end and x.end > start]
        raw = body[start:end].strip()
        found = list(dict.fromkeys(facts(sentence, owner, isinstance(record, Motive), target)))
        if not found or any(fact.target == "unknown" for fact in found):
            review.append(dict(record_id=record.id, start=start, end=end, text=raw,
                               evidence=ids, status="needs_review"))
        stack = STACK.search(raw)
        single_bonus = sum(f.relation == "BOOSTS" for f in found) == 1
        for i, fact in enumerate(found):
            key = f"effect:{record.id}:{clause_start}:{i}"
            count = int(stack[1]) if stack and single_bonus and fact.relation == "BOOSTS" else None
            graph.add_node(
                key, kind="effect", record_id=record.id, text=raw, start=start, end=end,
                trigger=trigger(sentence), max_stacks=count, **asdict(fact),
            )
            graph.add_node(fact.concept, kind=fact.concept.split(":")[0])
            graph.add_edge(entity(record), key, relation="HAS_EFFECT", evidence=ids)
            graph.add_edge(key, fact.concept, relation=fact.relation, evidence=ids)
            for item in ids:
                graph.add_edge(key, "evidence:" + item, relation="SUPPORTED_BY", evidence=[item])


def build_graph(tables, evidence):
    graph = nx.MultiDiGraph()
    pieces = defaultdict(list)
    review = []
    for item in evidence:
        pieces[item.record_id].append(item)
        graph.add_node("evidence:" + item.id, kind="evidence", id=item.id)
    for record, _, body in descriptions(tables):
        chunks = pieces[record.id]
        if not chunks or "".join(c.text for c in chunks) != body:
            raise ValueError(f"Bukti tidak lengkap: {record.id}")
        register(graph, record, [c.id for c in chunks])
        if not isinstance(record, Character):
            extract(graph, record, body, chunks, review)
    return graph, review


def character_ids(graph, query):
    matches = []
    for key, data in graph.nodes(data=True):
        if data["kind"] != "char":
            continue
        names = {data["name"], data["id"], data["name"].removesuffix(" II")}
        aliases = "|".join(re.escape(name) for name in sorted(names))
        match = re.search(rf"(?<!\w)(?:{aliases})(?!\w)", query, re.I)
        if match:
            matches.append((match.start(), key))
    return [key for _, key in sorted(matches)]


def neighbors(graph, node, relation=None, incoming=False, *, kind=None, target=None, rarity=None):
    if node not in graph:
        raise ValueError(f"Simpul tidak dikenal: {node}")
    edges = graph.in_edges if incoming else graph.out_edges
    for src, dst, data in edges(node, data=True):
        if relation is not None and data["relation"] != relation:
            continue
        other = graph.nodes[src if incoming else dst]
        if kind is not None and other["kind"] != kind:
            continue
        if target is not None and other.get("target") != target:
            continue
        if rarity is not None and other.get("rarity") != rarity:
            continue
        yield src, data["relation"], dst, data["evidence"]
