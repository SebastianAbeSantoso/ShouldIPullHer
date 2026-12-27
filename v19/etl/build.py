"""The ETL behind v19, from the saved sources to everything that v19 loads. Uses no network model and no API key.

    python build.py                     builds into output/ and compares every file with the frozen v19
    python build.py --out other_folder  builds somewhere else
    python build.py --twice             builds twice and compares the two as well

The steps, the inputs and the hashes are explained in ETL.md."""
import argparse
import importlib.util
import json
import platform
import shutil
import sys
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
from importlib import metadata
from pathlib import Path

HERE = Path(__file__).resolve().parent
INPUTS, SNAPSHOT, BASE = HERE / "inputs", "2026-12-26", "2026-12-19"
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE), str(HERE / "code")]
STAND_INS = [m for m in ("faiss", "networkx", "tokenizers") if importlib.util.find_spec(m) is None]
sys.path.append(str(HERE / "standins"))

import readings
from app import ingest


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def dump(graph):
    """The graph as lines, in the order in which the walks see it. The networkx version doesn't matter for this form."""
    line = lambda *x: json.dumps(x, ensure_ascii=False, sort_keys=True, default=list)
    lines = [line("node", n, dict(d)) for n, d in graph.nodes(data=True)]
    for n in graph.nodes:
        lines += [line("link", u, v, dict(d)) for u, v, d in graph.out_edges(n, data=True)]
    return "\n".join(lines) + "\n"


def check_inputs():
    """Every input against inputs/SHA256SUMS. A changed or missing file stops the build."""
    listed = dict(reversed(l.split("  ", 1)) for l in (INPUTS / "SHA256SUMS").read_text().splitlines())
    held = {str(p.relative_to(INPUTS)): digest(p) for p in sorted(INPUTS.rglob("*")) if p.is_file() and p.name != "SHA256SUMS"}
    wrong = sorted(k for k in listed.keys() | held.keys() if listed.get(k) != held.get(k))
    if wrong:
        raise SystemExit(f"Inputs differ from inputs/SHA256SUMS: {wrong}")
    return listed


def build(out, vectors=True, how=None):
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} is not empty. Delete it or choose another folder with --out.")
    report = dict(snapshot=SNAPSHOT, inputs=check_inputs(), counts={}, notes=[])
    count = report["counts"]
    print(f"1. Inputs: {len(report['inputs'])} files, all hashes as listed")

    data = out / "data"
    shutil.copytree(INPUTS / "base" / BASE, data / BASE)
    shutil.copytree(INPUTS / "curated", data / "curated")
    ingest.ROOT = out
    base = ingest.read_snapshot(BASE)
    count["base"] = {k: len(v) for k, v in base.items()}
    print(f"2. Base snapshot {BASE}: {count['base']}")

    ingest.publish(ingest.transform(base), data / SNAPSHOT)
    tables = ingest.read_snapshot(SNAPSHOT)
    count["snapshot"] = {k: len(v) for k, v in tables.items()}
    count["documents"] = dict(Counter(d.category for d in tables["documents"]))
    print(f"3. Snapshot {SNAPSHOT}: {count['snapshot']}")

    load = lambda name: json.loads((INPUTS / name).read_text("utf8"))
    rows = {k: [r.model_dump(mode="json") for r in v] for k, v in tables.items() if k != "documents"}
    how = how or load("settings.json")["settle"]
    names = (readings.BASE, readings.SECOND, *([readings.THIRD] if how == "vote" else []))
    if not (INPUTS / "extraction" / f"{names[-1]}.json").exists():
        raise SystemExit(f"The vote needs inputs/extraction/{names[-1]}.json, which isn't there yet. See RULE_120B.md.")
    effects, count["effects"] = readings.merge({n: load(f"extraction/{n}.json") for n in names}, rows, load("overrides.json"), how)
    report["settle"] = how
    write(data / "effects" / f"{SNAPSHOT}.json", json.dumps(effects, ensure_ascii=False, indent=1))
    print(f"4. Team effects: {count['effects']}")

    from app import effect_graph, embeddings, graph as gr, index as ix
    from app.evidence import make_evidence
    encoder = None
    if vectors and not STAND_INS:
        encoder = embeddings.MiniLM()
        tokenizer = encoder.tokenizer
    else:
        from standin_tokenizer import Tokenizer
        tokenizer = Tokenizer()
    items = make_evidence(tables, tokenizer)
    write(out / "index" / "passages.jsonl", "".join(json.dumps(asdict(i), ensure_ascii=False) + "\n" for i in items))
    count["passages"], count["texts"] = len(items), len({i.record_id for i in items})
    print(f"5. Passages: {count['passages']} from {count['texts']} texts, at most {embeddings.LIMIT} tokens each")

    first, _ = gr.build_graph(tables, items)
    index = ix.Index(None, [i.id for i in items], {i.id: i for i in items}, first, {})
    second = effect_graph.effect_index(index, SNAPSHOT, tokenizer).graph
    for name, graph in (("graph", first), ("graph_effects", second)):
        write(out / "index" / f"{name}.jsonl", dump(graph))
        links = Counter(d["relation"] for *_, d in graph.edges(data=True))
        count[name] = dict(nodes=graph.number_of_nodes(), links=graph.number_of_edges(), BOOSTS_TEAM=links["BOOSTS_TEAM"], HAS_EFFECT=links["HAS_EFFECT"])
    print(f"6. Graph from sentence patterns: {count['graph']}\n   Graph with the read effects:  {count['graph_effects']}")

    if encoder:
        import faiss
        import numpy as np
        array = encoder.encode([i.passage for i in items])
        flat = faiss.IndexFlatIP(embeddings.DIM)
        flat.add(array)
        np.save(out / "index" / "vectors.npy", array)
        (out / "index" / "vectors.faiss").write_bytes(faiss.serialize_index(flat).tobytes())
        write(out / "index" / "row_ids.json", json.dumps([i.id for i in items]))
        count["vectors"] = [flat.ntotal, flat.d]
        print(f"7. Vectors: {flat.ntotal} of {flat.d} numbers")
    else:
        report["notes"].append("vectors not built: " + ("missing packages: " + ", ".join(STAND_INS) if STAND_INS else "switched off"))
        print("7. Vectors: NOT BUILT here, " + report["notes"][-1].split(": ", 1)[1])

    report["outputs"] = {str(p.relative_to(out)): digest(p) for p in sorted(out.rglob("*"))
                         if p.is_file() and not p.relative_to(out).as_posix().startswith((f"data/{BASE}/", "data/curated/", "models/"))}
    write(out / "manifest.json", json.dumps(report, ensure_ascii=False, indent=1) + "\n")
    versions = {}
    for name in ("pandas", "pydantic", "numpy", "lxml", "faiss-cpu", "networkx", "tokenizers", "onnxruntime"):
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = None
    write(out / "machine.json", json.dumps(dict(python=platform.python_version(), system=platform.platform(), processor=platform.machine(),
                                                packages=versions, stand_ins=STAND_INS), indent=1) + "\n")
    return report


def compare(report, name="the frozen v19"):
    """Every output against reference.json, which was made from the frozen box itself."""
    saved = json.loads((HERE / "reference.json").read_text())
    expected = saved["outputs"]
    if report["settle"] != saved["settle"]:
        name += f" (which was built with the setting {saved['settle']}, so differences are expected)"
    got, bad = report["outputs"], 0
    for path in sorted(expected.keys() | got.keys()):
        if path.startswith("index/vectors"):
            print(f"   {path}: {'no reference, the frozen v19 makes its vectors at the start of each run' if path in got else 'not built here'}")
        elif path not in expected:
            print(f"   {path}: not in the frozen box")
        elif got.get(path) != expected[path]:
            bad += 1
            print(f"   {path}: DIFFERENT")
    same = sum(got.get(p) == h for p, h in expected.items())
    print(f"8. Compared with {name}: {same} of {len(expected)} files the same, {bad} different")
    return bad == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=HERE / "output")
    parser.add_argument("--no-vectors", action="store_true", help="leave the vectors out")
    parser.add_argument("--settle", choices=readings.SETTLE, help="who decides where the two models differ, in place of inputs/settings.json")
    parser.add_argument("--twice", action="store_true", help="build a second time in <out>-2 and compare")
    a = parser.parse_args()
    one = build(a.out, not a.no_vectors, a.settle)
    good = compare(one)
    if a.twice:
        two = build(a.out.with_name(a.out.name + "-2"), not a.no_vectors, a.settle)
        good = compare(two) and good
        differing = sorted(p for p in one["outputs"].keys() | two["outputs"].keys() if one["outputs"].get(p) != two["outputs"].get(p))
        print(f"9. The two builds: {len(one['outputs'])} files, " + (f"DIFFERENT: {differing}" if differing else "all the same"))
        good = good and not differing
    raise SystemExit(0 if good else 1)
