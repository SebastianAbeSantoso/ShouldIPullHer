"""The final run's answers. Plain RAG and the original come from commit be150c2, unchanged, as in run_original.py. v9 with the new prompt (N) and v19 (M) come as ready prompts.
One Qwen3.5 9B Q8 server writes for all four, three tries each: seeds 17, 18, 19, temperature 0.2, at most 2,048 tokens.
python -u run_akhir.py <soal.json> <N and M prompts.json> <out folder>"""
import json, os, re, sys, time
from pathlib import Path
BOX = Path(__file__).resolve().parent
sys.path[:0] = [str(BOX / "harness_faiss"), str(BOX / "original")]
STAND_IN = os.environ.get("STAND_IN")
if STAND_IN: sys.path.insert(0, str(BOX / "harness"))
import requests
import faiss
from app import graph as gr, index as ix, runtime
from app.evidence import make_evidence
from app.ingest import read_snapshot
from app.relations import VERSION
from evaluation import benchmark as B
SEEDS = (17, 18, 19); OUT = Path(sys.argv[3]); OUT.mkdir(exist_ok=True, parents=True)
if STAND_IN:
    os.environ["REPO"] = str(BOX / "original"); from setup_index import make
    index, encoder = make(); runtime.prepare_models = lambda: (Path("gemma.gguf"), Path("qwen.gguf")); runtime.stop_models = lambda: None
    from app.llm import ChatClient
    runtime.start_model = lambda weights, port: ChatClient(STAND_IN, weights.stem)
else:
    from app.embeddings import MiniLM
    encoder = MiniLM(); tables = read_snapshot(B.SNAPSHOT); items = make_evidence(tables, encoder.tokenizer)
    vec = faiss.IndexFlatIP(384); vec.add(encoder.encode([i.passage for i in items]))
    index = ix.Index(vec, [i.id for i in items], {i.id: i for i in items}, gr.build_graph(tables, items)[0], dict(model=VERSION, pending=0)); index.check()
cases = [dict(id=c["id"], question=c["question"]) for c in json.loads(Path(sys.argv[1]).read_text("utf8"))]
check = [] if STAND_IN else [dict(id="CHECK-F03", question="What does Gratia spend on Flowing Shield, who gets the shield and how long does it last?"), dict(id="CHECK-T04", question="Who can strengthen Cinderella's attacks?")]
gemma, qwen = runtime.prepare_models()
plain = B.prepare(OUT, "plain", cases, index, encoder, {"gemma": gemma}); print("PLAIN-SEARCHED", flush=True)
own = B.prepare(OUT, "gemma", check + cases, index, encoder, {"gemma": gemma}); print("ORIGINAL-SEARCHED", flush=True)
runtime.stop_models(); server = runtime.start_model(qwen, B.PORTS["qwen8"])
P = json.loads(Path(sys.argv[2]).read_text()); path = OUT / "answers-new.json"; new = json.loads(path.read_text()) if path.exists() else {}
def shown(text):
    parts = re.split(r"\**\s*(?:Answer|Jawaban)\s*:\s*\**", text or ""); return (parts[-1] if len(parts) > 1 else text or "").strip()
for s in SEEDS:
    B.SEED = s; client = B.Seeded(server)
    B.answer(OUT, f"original-{s}", (check if s == 17 else []) + cases, own, index, encoder, client)
    B.answer(OUT, f"plain-{s}", cases, plain, index, encoder, client)
    for p in P:
        k = f"{p['arm']}/{p['id']}/{s}"
        if k in new: continue
        t = time.time(); r = requests.post(server.url + "/chat/completions", json=dict(model=server.model, messages=p["messages"], temperature=B.TEMPERATURE, seed=s, max_tokens=B.MAX_TOKENS, stream=False), timeout=(10, 900)); r.raise_for_status()
        c = r.json()["choices"][0]; raw = c["message"]["content"] or ""
        new[k] = dict(raw=raw, a=shown(raw), end=c.get("finish_reason"), s=round(time.time() - t, 1)); path.write_text(json.dumps(new, ensure_ascii=False))
    print("SEED-DONE", s, flush=True)
print("FINAL-DONE", len(new), flush=True)
