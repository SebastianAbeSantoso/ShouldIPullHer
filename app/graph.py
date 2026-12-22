import re
from collections import defaultdict

import networkx as nx

from .evidence import descriptions
from .relations import analyze, patterns
from .schema import Document, Character, Motive, Psyche, Skill


def entity(record):
    if isinstance(record, Document):
        return record.id.replace(".", ":", 1)
    kind = {Character: "char", Skill: "skill", Psyche: "psyche", Motive: "motive"}[type(record)]
    return f"{kind}:{record.id}"


def register(graph, record, ids):
    node = entity(record)
    if isinstance(record, Document):
        graph.add_node(node, id=record.id, kind=record.category, name=record.name)
        if record.reward_type:
            graph.nodes[node]["reward_type"] = record.reward_type
        for key in ids:
            graph.add_edge(node, "evidence:" + key, relation="SUPPORTED_BY", evidence=[key])
        return
    fields = record.model_dump(mode="json", exclude={"profile", "note", "effect", "attunements"})
    if isinstance(record, Skill):
        fields["skill_kind"] = fields.pop("kind")
    graph.add_node(node, kind=node.split(":")[0], **fields)
    for key in ids:
        graph.add_edge(node, "evidence:" + key, relation="SUPPORTED_BY", evidence=[key])

    if isinstance(record, (Character, Motive)):
        if isinstance(record, Motive):
            graph.nodes[node]["attunements"] = record.attunements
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


def build_graph(tables, evidence):
    graph = nx.MultiDiGraph()
    graph.graph["psyche"] = {
        "meaning": "Psyche is cumulative upgrade rank, separate from character level. "
                   "Initial acquisition starts at P0. Each duplicate up to the sixth supplies a Trait "
                   "for the next rank. Two duplicates applied means P2, unlocking both P1 and P2. "
                   "One duplicate alone allows P1. Traits can have other sources. "
                   "A rank mentioned in a comparison does not prove ownership.",
        "source": "https://gamemarket.gg/news/silver-palace/is-silver-palace-a-gacha-game-rates-pity-and-banners",
        "ranks": {f"P{n}": dict(unlocked=[f"P{i}" for i in range(1, n+1)],
                                 next_rank=f"P{n+1}" if n < 6 else None) for n in range(7)},
    }
    rules = patterns(c.attribute for c in tables["characters"])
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
        if isinstance(record, (Character, Document)):
            continue
        edges, unmatched = analyze(body, rules)
        for (relation, element), spans in edges.items():
            node = "element:" + element
            graph.add_node(node, kind="element", name=element)
            ids = [c.id for c in chunks if any(c.start < end and c.end > start for start, end in spans)]
            graph.add_edge(entity(record), node, relation=relation, evidence=ids, spans=spans)
        for item in unmatched:
            ids = [c.id for c in chunks if c.start < item["end"] and c.end > item["start"]]
            review.append(dict(record_id=record.id, source=chunks[0].source, evidence=ids, **item))
    mapping = {r.id: entity(r) for rows in tables.values() for r in rows}
    for doc in tables.get("documents", []):
        node = entity(doc)
        ids = [c.id for c in pieces[doc.id]]
        for edge in doc.links:
            other = mapping.get(edge.target, edge.target)
            if other not in graph:
                kind, value = other.split(":", 1)
                graph.add_node(other, kind=kind, name=value.replace("-", " ").title())
            src, dst = (other, node) if edge.reverse else (node, other)
            proof = [c.id for c in pieces[edge.target]] if edge.relation == "GOVERNED_BY" else ids
            graph.add_edge(src, dst, relation=edge.relation, evidence=proof)
    for node, data in list(graph.nodes(data=True)):
        if data["kind"] == "class" and "rule.motive-identity" in mapping:
            graph.add_edge(node, mapping["rule.motive-identity"], relation="GOVERNED_BY",
                           evidence=[c.id for c in pieces["rule.motive-identity"]])
        if data["kind"] not in ("char", "skill", "motive", "psyche"):
            continue
        for field, relation in (("rarity","HAS_RARITY"), ("level","HAS_LEVEL"), ("skill_kind","HAS_TYPE")):
            if field in data:
                target = f"{field}:{data[field]}"
                graph.add_node(target, kind=field, name=str(data[field]))
                graph.add_edge(node, target, relation=relation, evidence=[data["id"]])
        if data["kind"] == "motive":
            passive = "passive:" + data["id"]
            graph.add_node(passive, kind="passive", name=data["passive"])
            graph.add_edge(node, passive, relation="HAS_PASSIVE", evidence=[data["id"]])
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
