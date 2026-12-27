"""Makes the prompts for v19, from the saved scores. No language model.
python -u run_merged.py <skor.json> <prompts.json>"""
import json, os, statistics as st, sys
from pathlib import Path
BOX = Path(os.environ.get("BOX", "/content/papanbox")); os.environ["SNAPSHOT"] = "2026-12-26"
exec((BOX / "start18.py").read_text())
import run_routes as R
from app.answer import Conversation
from papan import base
from papan.merged import ROOM, Merged
from papan.rounds import Once
from run_facts import Keep
from run_walker import hit
encoder = Once(encoder); scores = json.loads(Path(sys.argv[1]).read_text()); out = []
for c in json.loads((BOX / "soal_dasar.json").read_text("utf8")):
    q = c["question"]; r = Merged(facts, encoder, q); pool = r.pool(); m = {i: scores[c["id"]]["link"][i] for i in pool}; steps = r.steps(m); ids = r.best(m); text = r.text(ids)
    client = Keep(); Conversation(facts.index, encoder, "2026-12-26", client=client).generate(R.info_for(r.finder, q, [facts.index.evidence[i] for i in ids], text), evaluate=True, max_tokens=2048)
    sent = json.loads(client.sent["prompt"])
    out.append(dict(arm="M", id=c["id"], kind=c["kind"], ids=ids, tokens=r.finder.count_whole(text), found=[hit(ids, g) for g in c["source_groups"]], parts=[len(x) for x in steps], reached=[[hit(x, g) for g in c["source_groups"]] for x in steps], messages=base.messages(sent["question"], sent["passages"], sent["language"])))
Path(sys.argv[2]).write_text(json.dumps(out, ensure_ascii=False))
for kind in ("decision", "factual"):
    x = [p for p in out if p["kind"] == kind]; print("SUM", kind, "facts", sum(sum(p["found"]) for p in x), "of", sum(len(p["found"]) for p in x), "| tokens", round(st.mean(p["tokens"] for p in x)), "max", max(p["tokens"] for p in x), "| lost", [p["id"] for p in x if kind == "factual" and not all(p["found"])])
print("PROMPTS-DONE", len(out), "room", ROOM)
for p in out:
    print("ROW", p["id"], p["tokens"], p["parts"], [sum(x) for x in p["reached"]], "of", len(p["found"]))
for n, name in enumerate(("v9's half", "own pages", "best scores")):
    print("STEP", name, "facts", {k: sum(sum(p["reached"][n]) for p in out if p["kind"] == k) for k in ("decision", "factual")})
