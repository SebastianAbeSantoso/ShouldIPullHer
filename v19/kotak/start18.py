import os, sys
SNAP = os.environ.get("SNAPSHOT", "2026-12-22")
B = os.environ.get("BOX", "/content/papanbox")
os.environ["REPO"] = B + "/repo"
sys.path[:0] = [B + "/harness", B + "/repo", B]
import subprocess, importlib, importlib.util
if importlib.util.find_spec("onnxruntime") is None:
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "onnxruntime==1.32.0"], check=True); importlib.invalidate_caches()
import importlib.metadata as im
have = {}
for name in ("tokenizers", "onnxruntime"):
    try: have[name] = im.version(name)
    except im.PackageNotFoundError: have[name] = None
real = all(have.values())
if real and os.path.exists(B + "/harness/tokenizers.py"): os.remove(B + "/harness/tokenizers.py")
from app.effect_graph import effect_index
from papan.board import Facts
if real:
    import faiss
    from app import graph as gr, index as ix
    from app.embeddings import MiniLM
    from app.evidence import make_evidence
    from app.ingest import read_snapshot
    from app.relations import VERSION
    encoder = MiniLM(); tables = read_snapshot(SNAP); items = make_evidence(tables, encoder.tokenizer)
    vec = faiss.IndexFlatIP(384); vec.add(encoder.encode([i.passage for i in items]))
    index = ix.Index(vec, [i.id for i in items], {i.id: i for i in items}, gr.build_graph(tables, items)[0], dict(model=VERSION, pending=0)); index.check()
else:
    from setup_index import make
    index, encoder = make()
facts = Facts(effect_index(index, SNAP, encoder.tokenizer))
near = lambda text: index.search(encoder, text, 1)[0][0]
print("search model:", "real MiniLM" if real else "stand-in", have)
