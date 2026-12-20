import re
from collections import defaultdict

import networkx as nx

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


def attach(graph, record, body, pieces, result, review):
    def supporting(start, end):
        return [p.id for p in pieces if p.start < end and p.end > start]

    if result is None:
        review.append(dict(record_id=record.id, start=0, end=len(body), text=body,
                           evidence=supporting(0, len(body)), status="pending"))
        return
    graph.nodes[entity(record)]["context"] = [
        {**note, "evidence": supporting(note["start"], note["end"])}
        for note in result.context
    ]
    for start, end, reason in result.review:
        review.append(dict(record_id=record.id, start=start, end=end, text=body[start:end],
                           evidence=supporting(start, end), status="needs_review", reason=reason))

    owner = getattr(record, "character_id", record.id)
    for i, (fact, start, end) in enumerate(result.effects):
        concept = fact.concept
        kind, name = concept.split(":")
        if kind == "state":
            name = name.removesuffix("-state")
        if kind in ("state", "action"):
            concept = f"{kind}:{owner}:{name}"
        key = f"effect:{record.id}:{i}"
        ids = supporting(start, end)
        graph.add_node(
            key, kind="effect", record_id=record.id, text=body[start:end], start=start, end=end,
            concept=concept, **fact.model_dump(exclude={"concept"}),
        )
        graph.add_node(concept, kind=kind)
        graph.add_edge(entity(record), key, relation="HAS_EFFECT", evidence=ids)
        graph.add_edge(key, concept, relation=fact.relation, evidence=ids)
        for item in ids:
            graph.add_edge(key, "evidence:" + item, relation="SUPPORTED_BY", evidence=[item])


def build_graph(tables, evidence, extractions):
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
            attach(graph, record, body, chunks, extractions.get(record.id), review)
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
