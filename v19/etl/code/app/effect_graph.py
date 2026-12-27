"""A second graph for the team questions, built from the effects that a model read out of the game texts.

The graph from sentence patterns stays as it is, and every other question still uses it.
"""
import hashlib
import json
import re

from .effect_search import link_team_rules
from .evidence import make_evidence
from .graph import build_graph, entity
from .index import Index
from .ingest import ROOT, read_snapshot
from .relations import ELEMENTS

RULES = ("team-capacity", "separate-teams", "split-room-reuse")

TEAM = ("whole team", "teammates except self")


def load(snapshot):
    """The saved effects for this catalog, or None if there are none or the texts have changed since."""
    path, folder = ROOT / "data" / "effects" / f"{snapshot}.json", ROOT / "data" / snapshot
    if not path.exists():
        return None
    data = json.loads(path.read_text("utf8"))
    texts = b"".join((folder / f"{name}.jsonl").read_bytes() for name in ("skills", "psyche", "motives"))
    return data if hashlib.sha256(texts).hexdigest() == data["catalog_sha256"] else None


def team_rules(tables):
    """The missing rules as catalog records, in the same form as the ones that are there."""
    folder = ROOT / "data" / "curated"
    links = json.loads((folder / "manifest.json").read_text("utf8"))["sources"]
    model = next(d for d in tables["documents"] if d.id == "rule.phase-transition")
    held = {d.id for d in tables["documents"]}
    for line in (folder / "mechanics.jsonl").read_text("utf8").splitlines():
        row = json.loads(line)
        if row["id"] in RULES and "rule." + row["id"] not in held:
            yield model.model_copy(update=dict(id="rule." + row["id"], name=row["id"].replace("-", " ").capitalize(),
                                               text=row["rule"], source=links[row["source"]]))


def effect_index(index, snapshot, tokenizer):
    """The same passages and vectors with the new graph and the team rules. Built once per index."""
    if not hasattr(index, "effects"):
        index.effects, saved = None, load(snapshot)
        if saved:
            tables = read_snapshot(snapshot)
            rules = list(team_rules(tables))
            tables["documents"] = [*tables["documents"], *rules]
            extra = make_evidence(dict(characters=[], skills=[], psyche=[], motives=[], documents=rules), tokenizer)
            evidence = {**index.evidence, **{e.id: e for e in extra}}
            graph = build(tables, list(evidence.values()), saved)
            link_team_rules(graph, ["phase-transition", *RULES])
            index.effects = Index(index.vectors, index.row_ids, evidence, graph, index.extraction)
    return index.effects


def element_of(effect):
    """'' in the file means every element. A bonus limited to one attack type is not a general bonus."""
    text = effect.get("element", "").strip().lower()
    if text in ("", "all", "any", "none", "general"):
        return "general"
    return text if text in ELEMENTS.split() else None


def build(tables, evidence, extraction):
    graph, _ = build_graph(tables, evidence)
    graph.remove_edges_from([(s, d, k) for s, d, k, x in graph.edges(keys=True, data=True) if x["relation"] == "BOOSTS_TEAM"])
    chunks = {}
    for item in evidence:
        chunks.setdefault(item.record_id, []).append(item)
    nodes = {r.id: entity(r) for name in ("skills", "psyche", "motives") for r in tables[name]}
    unknown = extraction["records"].keys() - nodes.keys()
    if unknown:
        raise ValueError(f"Not in this catalog: {sorted(unknown)}")
    links = {}
    for record, row in extraction["records"].items():
        for number, effect in enumerate(row.get("effects", []), 1):
            if effect["problems"]:
                continue
            quotes = [re.sub(r"\s+", " ", q)[:40] for q in effect["quotes"]]
            ids = [c.id for c in chunks[record] if any(q in re.sub(r"\s+", " ", c.text) for q in quotes)] or [c.id for c in chunks[record]]
            node = f"effect:{record}.{number}"
            graph.add_node(node, kind="effect", name=f"{effect['changes']} {effect['direction']}", needs=row["needs"], quotes=list(effect["quotes"]),
                           **{k: effect[k] for k in ("receiver", "changes", "direction", "element", "amount", "trigger", "duration", "stacks")})
            graph.add_edge(nodes[record], node, relation="HAS_EFFECT", evidence=ids)
            if effect["receiver"] in TEAM and effect["changes"] == "damage dealt" and effect["direction"] == "up":
                element = element_of(effect)
                if element is None:
                    continue
                links.setdefault((nodes[record], "element:" + element), []).extend(ids)
    for (source, target), ids in links.items():
        graph.add_node(target, kind="element", name=target.split(":")[1])
        graph.add_edge(source, target, relation="BOOSTS_TEAM", evidence=list(dict.fromkeys(ids)))
    return graph
