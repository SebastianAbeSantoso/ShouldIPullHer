"""Three versions, their own search: V = v9 as it is, N = v9 with the new prompt, B = the base. Makes the prompts only, no language model.
python -u run_base.py <start.py> <out.json>"""
import json, sys, time
from pathlib import Path
exec(open(sys.argv[1]).read())
import run_routes as R
from app.answer import Conversation
from papan import base
from papan.cards import cards
from papan.paths import Paths
from papan.routes import pool
from papan.rounds import Once
from run_facts import Keep
from run_walker import hit
HERE = Path(__file__).parent
encoder = Once(encoder)
def old(question, ids, text):
    """The prompt that the original's writer sends for these cards."""
    info = R.info_for(Paths(facts, encoder, question), question, [facts.index.evidence[i] for i in ids], text); client = Keep()
    Conversation(facts.index, encoder, "2026-12-22", client=client).generate(info, evaluate=True, max_tokens=2048)
    return [dict(role="system", content=client.sent["system"]), dict(role="user", content=client.sent["prompt"])]
def new(question, ids, text):
    sent = json.loads(old(question, ids, text)[1]["content"])
    return base.messages(sent["question"], sent["passages"], sent["language"])
out = []
for c in json.loads((HERE / "soal_dasar.json").read_text("utf8")):
    q = c["question"]; t = time.time()
    f = Paths(facts, encoder, q); ids, text = cards(f, pool(f, f.near())); a = time.time()
    ids2, text2, size2 = base.search(facts, encoder, q); b = time.time()
    held = dict(V=(ids, text, f.tokens, a - t), B=(ids2, text2, size2, b - a))
    for v, (i, x, n, s) in held.items():
        for arm, make in dict(V=dict(V=old, N=new), B=dict(B=new))[v].items():
            out.append(dict(arm=arm, id=c["id"], kind=c["kind"], ids=i, tokens=n, search_s=round(s, 2), found=[hit(i, g) for g in c["source_groups"]], messages=make(q, i, x)))
    print("ROW", c["id"], {v: (h[2], sum(hit(h[0], g) for g in c["source_groups"])) for v, h in held.items()}, "of", len(c["source_groups"]), flush=True)
Path(sys.argv[2]).write_text(json.dumps(out, ensure_ascii=False))
for kind in ("decision", "factual"):
    for arm in "VNB":
        r = [x for x in out if x["arm"] == arm and x["kind"] == kind]
        print("SUM", kind, arm, "facts", sum(sum(x["found"]) for x in r), "of", sum(len(x["found"]) for x in r), "| whole questions", sum(all(x["found"]) for x in r), "of", len(r), "| tokens mean", round(sum(x["tokens"] for x in r) / len(r)), "most", max(x["tokens"] for x in r))
print("PROMPTS-DONE", flush=True)
