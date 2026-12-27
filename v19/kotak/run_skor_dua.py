"""Scores v18's pool for the questions in the box with the cross-encoder, nothing else. The scoring is run_rank.py's, word for word.
BOX=<box with the questions> python -u run_skor_dua.py <skor.json> <check question json> <saved scores json>"""
import json, os, statistics as st, sys, time
from pathlib import Path
BOX = Path(os.environ["BOX"]); os.environ["SNAPSHOT"] = "2026-12-26"
STAND_IN = os.environ.get("STAND_IN")
if not STAND_IN: import torch, transformers
exec((BOX / "start18.py").read_text())
from papan.rank import Ranked
from papan.rounds import Once
encoder = Once(encoder); MODEL = "BAAI/bge-reranker-v2-m3"; info = {}
if STAND_IN:
    import re
    def score(pairs, size=0):
        w = lambda t: set(re.findall(r"\w{4,}", t.lower())); return [len(w(q) & w(p)) / (len(w(p)) ** .5 + 1) for q, p in pairs]
else:
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    if not torch.cuda.is_available(): raise SystemExit("no GPU")
    rev = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"; tok = AutoTokenizer.from_pretrained(MODEL, revision=rev)
    net = AutoModelForSequenceClassification.from_pretrained(MODEL, revision=rev, torch_dtype=torch.float32).eval().half().cuda()
    info = dict(model=MODEL, revision=rev, gpu=torch.cuda.get_device_name(0)); cut = 0
    def score(pairs, size=32):
        """One number per pair, from the longest pair to the shortest so that a batch has little padding."""
        global cut
        order = sorted(range(len(pairs)), key=lambda i: -len(pairs[i][0]) - len(pairs[i][1])); out = [0.0] * len(pairs)
        with torch.inference_mode():
            for k in range(0, len(order), size):
                part = order[k:k + size]; x = tok([pairs[i][0] for i in part], [pairs[i][1] for i in part], padding=True, truncation="only_second", max_length=1024, return_tensors="pt")
                cut += int((x["attention_mask"].sum(1) >= 1024).sum()); y = net(**x.to(net.device)).logits.view(-1).float().cpu().tolist()
                for i, v in zip(part, y): out[i] = v
        return out
def run(q):
    t = time.time(); r = Ranked(facts, encoder, q); pool = r.pool(); reads = {i: r.reads(i) for i in pool}; a = time.time() - t
    t = time.time(); s = dict(zip(pool, score([(q, x) for x in reads.values()]))); return s, a, time.time() - t
c = json.loads(Path(sys.argv[2]).read_text("utf8")); old = json.loads(Path(sys.argv[3]).read_text())[c["id"]]["link"]; new = run(c["question"])[0]
gap = max(abs(old[i] - v) for i, v in new.items() if i in old); print("CHECK", c["id"], "pool", len(new), "same passages", all(i in old for i in new), "largest gap", round(gap, 5), flush=True)
if not STAND_IN and gap > 0.01: raise SystemExit("scores differ from the saved ones")
out, prep, secs = {}, [], []
for c in json.loads((BOX / "soal_dasar.json").read_text("utf8")):
    s, a, b = run(c["question"]); out[c["id"]] = dict(link=s); prep.append(a); secs.append(b); Path(sys.argv[1]).write_text(json.dumps(out)); print("SCORED", c["id"], "pool", len(s), "prep", round(a, 2), "score", round(b, 2), flush=True)
info.update(prep_mean=round(st.mean(prep), 2), prep_max=round(max(prep), 2), score_mean=round(st.mean(secs), 2), score_max=round(max(secs), 2), pool_mean=round(st.mean(len(x["link"]) for x in out.values())))
if not STAND_IN: info.update(cut_pairs=cut, gpu_gb_peak=round(torch.cuda.max_memory_allocated() / 2**30, 2))
print("INFO", json.dumps(info)); print("SKOR-DONE", len(out), flush=True)
