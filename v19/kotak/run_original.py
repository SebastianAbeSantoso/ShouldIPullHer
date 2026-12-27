"""Plain RAG and the original, both from the repo at be150c2, unchanged. Same Qwen, settings and budget as the benchmark."""
import json, sys, time
from pathlib import Path
BOX = Path(__file__).resolve().parent
sys.path[:0] = [str(BOX / "harness_faiss"), str(BOX / "original")]
import faiss
from app import graph as gr, index as ix, runtime
from app.embeddings import MiniLM
from app.evidence import make_evidence
from app.ingest import read_snapshot
from app.relations import VERSION
from evaluation import benchmark as B

encoder = MiniLM(); tables = read_snapshot(B.SNAPSHOT); items = make_evidence(tables, encoder.tokenizer)
vec = faiss.IndexFlatIP(384); vec.add(encoder.encode([i.passage for i in items]))
index = ix.Index(vec, [i.id for i in items], {i.id: i for i in items}, gr.build_graph(tables, items)[0], dict(model=VERSION, pending=0)); index.check()
print("passages", len(items), flush=True)
OUT = Path("/content/results-tiers"); OUT.mkdir(exist_ok=True)
cases = [dict(id=c["id"], question=c["question"]) for c in json.loads((BOX / "soal.json").read_text("utf8"))]
check = [dict(id="CHECK-F03", question="What does Gratia spend on Flowing Shield, who gets the shield and how long does it last?"), dict(id="CHECK-T04", question="Who can strengthen Cinderella's attacks?")]
gemma, qwen = runtime.prepare_models()
weights = {"gemma": gemma}
plain = B.prepare(OUT, "plain", cases, index, encoder, weights)
own = B.prepare(OUT, "gemma", check + cases, index, encoder, weights)
order = {c["id"]: [e.id for _, e in index.search(encoder, c["question"], len(index.evidence))] for c in cases}
(OUT / "faiss-order.json").write_text(json.dumps(order))
runtime.stop_models()
client = B.Seeded(runtime.start_model(qwen, B.PORTS["qwen8"]))
B.answer(OUT, "original", check + cases, own, index, encoder, client)
B.answer(OUT, "plain", cases, plain, index, encoder, client)
print("ORIGINAL-DONE", flush=True)
