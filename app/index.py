import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory

import faiss
import networkx as nx
import numpy as np

from .embeddings import DIM, LIMIT, MODEL, REVISION, MiniLM, digest
from .effects import load_extractions
from .evidence import Evidence, Parent, make_evidence, parents
from .graph import build_graph
from .ingest import ROOT, read_snapshot, version_name

FILES = ("evidence.jsonl", "row_ids.json", "vectors.faiss", "graph.json", "review.jsonl")


def settings(version):
    return {
        "schema": 2,
        "snapshot": version,
        "data_sha256": digest(ROOT / "data" / version / "manifest.json"),
        "model": MODEL,
        "revision": REVISION,
        "dimensions": DIM,
        "token_limit": LIMIT,
        "pooling": "masked_mean_l2",
        "metric": "IndexFlatIP",
    }


def write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True), encoding="utf-8")


def write_lines(path, rows):
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")


@dataclass
class Index:
    vectors: faiss.Index
    row_ids: list[str]
    evidence: dict[str, Evidence]
    graph: nx.MultiDiGraph
    extraction: dict
    parents: dict[str, Parent] = field(init=False)

    def __post_init__(self):
        self.parents = parents(self.evidence.values())

    def parent(self, child_id):
        return self.parents[self.evidence[child_id].record_id]

    def check(self):
        if self.vectors.d != DIM or self.vectors.metric_type != faiss.METRIC_INNER_PRODUCT:
            raise ValueError("Konfigurasi vektor tidak cocok")
        if self.vectors.ntotal != len(self.evidence) or self.row_ids != list(self.evidence):
            raise ValueError("Urutan ID bukti tidak cocok dengan indeks")
        expected = {"evidence:" + key for key in self.row_ids}
        actual = {key for key, node in self.graph.nodes(data=True) if node["kind"] == "evidence"}
        if expected != actual:
            raise ValueError("Bukti graf berbeda dari bukti FAISS")
        for key, node in self.graph.nodes(data=True):
            if node["kind"] != "effect":
                continue
            facts = [(d["relation"], dst) for _, dst, d in self.graph.out_edges(key, data=True)
                     if d["relation"] != "SUPPORTED_BY"]
            if self.graph.in_degree(key) != 1 or facts != [(node["relation"], node["concept"])]:
                raise ValueError(f"Relasi efek tidak konsisten: {key}")
        for _, _, edge in self.graph.edges(data=True):
            if not edge["evidence"] or not all(key in self.evidence for key in edge["evidence"]):
                raise ValueError(f"Sumber relasi tidak valid: {edge}")

    def search(self, model, query, k=10):
        if not query.strip() or k <= 0:
            raise ValueError("Kueri harus terisi dan k harus positif")
        return self._rank(model.encode([query]), k)

    def _rank(self, vector, k):
        scores, rows = self.vectors.search(vector, min(k, self.vectors.ntotal))
        return [(float(score), self.evidence[self.row_ids[row]])
                for score, row in zip(scores[0], rows[0])]

    def search_parents(self, model, query, k=10):
        if not query.strip() or k <= 0:
            raise ValueError("Kueri harus terisi dan k harus positif")
        vector = model.encode([query])
        limit = min(k, len(self.parents))
        size = limit
        while size:
            hits = {}
            for score, child in self._rank(vector, size):
                hits.setdefault(child.record_id, (score, child, self.parent(child.id)))
                if len(hits) == limit:
                    return list(hits.values())
            if size >= self.vectors.ntotal:
                break
            size = min(size * 2, self.vectors.ntotal)
        if limit:
            raise ValueError("Jumlah induk pada indeks tidak sesuai")
        return []


def build(snapshot, offline=False, allow_partial=False):
    version = version_name(snapshot)
    tables = read_snapshot(version)
    results, extraction = load_extractions(tables, allow_partial)
    model = MiniLM(offline)
    items = make_evidence(tables, model.tokenizer)
    graph, review = build_graph(tables, items, results)
    vectors = faiss.IndexFlatIP(DIM)
    vectors.add(model.encode([item.passage for item in items]))
    row_ids = [item.id for item in items]
    index = Index(vectors, row_ids, {item.id: item for item in items}, graph, extraction)
    index.check()

    output = ROOT / "indexes" / version
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as temp:
        folder = Path(temp)
        write_lines(folder / "evidence.jsonl", (asdict(item) for item in items))
        write_lines(folder / "review.jsonl", review)
        write_json(folder / "row_ids.json", row_ids)
        write_json(folder / "graph.json", nx.node_link_data(graph, name="node_id", edges="edges"))
        (folder / "vectors.faiss").write_bytes(faiss.serialize_index(vectors).tobytes())
        meta = settings(version)
        meta["extraction"] = extraction
        meta["files"] = {name: digest(folder / name) for name in FILES}
        write_json(folder / "manifest.json", meta)
        for name in (*FILES, "manifest.json"):
            (folder / name).replace(output / name)
    return {
        "records": sum(map(len, tables.values())), "vectors": vectors.ntotal,
        "extractor": extraction["model"], "processed": extraction["processed"],
        "pending": extraction["pending"],
        "nodes": graph.number_of_nodes(), "edges": graph.number_of_edges(),
        "effects": sum(n["kind"] == "effect" for _, n in graph.nodes(data=True)),
        "needs_review": len(review) - extraction["pending"],
    }


def load(snapshot):
    version = version_name(snapshot)
    read_snapshot(version)
    folder = ROOT / "indexes" / version
    meta = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    checksums = meta.pop("files")
    extraction = meta.pop("extraction", None)
    if not extraction or meta != settings(version):
        raise ValueError("Versi indeks berbeda. Jalankan build kembali.")
    for name in FILES:
        if digest(folder / name) != checksums[name]:
            raise ValueError(f"Indeks berubah: {name}. Jalankan build kembali.")
    with (folder / "evidence.jsonl").open(encoding="utf-8") as stream:
        items = [Evidence(**json.loads(line)) for line in stream]
    index = Index(
        faiss.deserialize_index(np.fromfile(folder / "vectors.faiss", dtype=np.uint8)),
        json.loads((folder / "row_ids.json").read_text(encoding="utf-8")),
        {item.id: item for item in items},
        nx.node_link_graph(json.loads((folder / "graph.json").read_text(encoding="utf-8")),
                           name="node_id", edges="edges"),
        extraction,
    )
    index.check()
    return index
