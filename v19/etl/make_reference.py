"""Makes reference.json from the frozen v19 itself: its saved files, and the passages and graphs that its own code builds from them.

    python make_reference.py <path to beku-v19/kotak> [the setting it was built with]

It takes the snapshot, the effects file and the code from the frozen folder, not from this one. Needed once."""
import json
import sys
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

HERE, BOX = Path(__file__).resolve().parent, Path(sys.argv[1]).resolve()
sys.dont_write_bytecode = True
sys.path[:0] = [str(BOX / "repo"), str(BOX / "harness")]
from app import effect_graph, graph as gr, index as ix
from app.evidence import make_evidence
from app.ingest import read_snapshot
from tokenizers import Tokenizer

SNAPSHOT, data = "2026-12-26", BOX / "repo" / "data"
digest = lambda raw: sha256(raw).hexdigest()


def dump(graph):
    line = lambda *x: json.dumps(x, ensure_ascii=False, sort_keys=True, default=list)
    lines = [line("node", n, dict(d)) for n, d in graph.nodes(data=True)]
    for n in graph.nodes:
        lines += [line("link", u, v, dict(d)) for u, v, d in graph.out_edges(n, data=True)]
    return "\n".join(lines) + "\n"


out = {f"data/{SNAPSHOT}/{p.name}": digest(p.read_bytes()) for p in sorted((data / SNAPSHOT).iterdir())}
out[f"data/effects/{SNAPSHOT}.json"] = digest((data / "effects" / f"{SNAPSHOT}.json").read_bytes())
tables, tokenizer = read_snapshot(SNAPSHOT), Tokenizer()
items = make_evidence(tables, tokenizer)
out["index/passages.jsonl"] = digest("".join(json.dumps(asdict(i), ensure_ascii=False) + "\n" for i in items).encode())
first, _ = gr.build_graph(tables, items)
index = ix.Index(None, [i.id for i in items], {i.id: i for i in items}, first, {})
second = effect_graph.effect_index(index, SNAPSHOT, tokenizer).graph
out["index/graph.jsonl"], out["index/graph_effects.jsonl"] = digest(dump(first).encode()), digest(dump(second).encode())
(HERE / "reference.json").write_text(json.dumps(dict(made_from=f"{BOX.parent.name}/{BOX.name}", settle=sys.argv[2] if len(sys.argv) > 2 else "overrides", outputs=out), indent=1) + "\n")
same = {p.relative_to(HERE / "code"): p.read_bytes() == (BOX / "repo" / p.relative_to(HERE / "code")).read_bytes() for p in (HERE / "code").rglob("*.py")}
print(len(out), "references. Code files the same as in the frozen box:", sum(same.values()), "of", len(same))
