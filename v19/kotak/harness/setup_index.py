import sys, re, zlib, math, os
sys.path.insert(0, "/content/papanbox/harness"); sys.path.insert(0, os.environ.get("REPO", "/content/papanbox/repo"))
sys.dont_write_bytecode = True
import numpy as np
import tokenizers
from app import index as ix, graph as gr
from app.evidence import make_evidence
from app.ingest import read_snapshot
from app.relations import VERSION
import faiss
class Lexical:
    """Hashed bag of words in place of MiniLM. Ranking differs from the real encoder."""
    def __init__(self): self.tokenizer = tokenizers.Tokenizer(); self.df = None
    def raw(self, t):
        v = np.zeros(384, "float32")
        for w in re.findall(r"\w{3,}", t.lower()):
            v[zlib.crc32(w.rstrip("s").encode()) % 384] += (self.df.get(w, 1.0) if self.df else 1.0)
        return v / (np.linalg.norm(v) or 1)
    def encode(self, texts, batch_size=16): return np.vstack([self.raw(t) for t in texts]).astype("float32")
def make():
    enc = Lexical(); tables = read_snapshot(os.environ.get("SNAPSHOT", "2026-12-22")); items = make_evidence(tables, enc.tokenizer)
    from collections import Counter
    c = Counter(w for i in items for w in set(re.findall(r"\w{3,}", i.passage.lower())))
    enc.df = {w: math.log(len(items) / n) for w, n in c.items()}
    g, review = gr.build_graph(tables, items)
    vec = faiss.IndexFlatIP(384); vec.add(enc.encode([i.passage for i in items]))
    index = ix.Index(vec, [i.id for i in items], {i.id: i for i in items}, g, dict(model=VERSION, pending=0))
    index.check()
    return index, enc
