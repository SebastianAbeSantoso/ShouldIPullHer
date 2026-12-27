"""Does the walker find the passages an answer needs? No language model is called."""
import json
import time
from pathlib import Path

from app.retrieval import Retrieval
from papan.walker import Walker

NAMES = ("start", "one", "several", "one plain", "several plain")
HERE = Path(__file__).parent


def hit(ids, group):
    return any(i == n or i.startswith(n + ".") and i[len(n) + 1:].isdigit() for i in ids for n in group)


def rows(questions):
    known = [c for c in json.loads(Path(questions).read_text("utf8"))["cases"] if "source_groups" in c]
    return known + json.loads((HERE / "cases_walker.json").read_text("utf8"))


def main(facts, encoder, questions):
    out = []
    for case in rows(questions):
        row = dict(id=case["id"])
        for name in NAMES:
            t = time.perf_counter()
            if name == "start":
                r = Retrieval(facts.index, encoder, case["question"]); items = r.select(); ids, tokens = [i.id for i in items], r.count("\n\n".join(f"[{e.id}] {e.title}\n{e.text}" for e in items))
            else:
                r = Walker(facts, encoder, case["question"]); r.fill_in = "plain" not in name; g = r.find("several" in name); ids, tokens = [i for x in g.values() for i in x], r.used_tokens
            row[name] = [hit(ids, g) for g in case["source_groups"]], tokens, round(1000 * (time.perf_counter() - t))
        reach = {i for w in r.walks.values() for k in w for i in k}
        row.update(reachable=[hit(reach, g) for g in case["source_groups"]], starts=r.starts, top=round(max(r.scores.values()), 3))
        def rank(w, g): return next((n for n, k in enumerate(sorted(w, key=lambda k: -w[k][0]), 1) if hit(k, g)), 0)
        row["ranks"] = [[(rank(w, g), len(w)) for w in r.walks.values()] for g in case["source_groups"]]
        out.append(row)
        print(row["id"], *[f"{n} {''.join('Y' if x else '-' for x in row[n][0])} {row[n][1]}t {row[n][2]}ms |" for n in NAMES], "reach", "".join("Y" if x else "-" for x in row["reachable"]), row["top"], row["ranks"] if row["id"][0] in "WT" else "", [s.split(":")[-1] for s in r.starts])
    for kind, part in (("factual", [r for r in out if r["id"][0] != "W"]), ("two links", [r for r in out if r["id"][0] == "W"])):
        print(kind, {n: f"{sum(sum(r[n][0]) for r in part)}/{sum(len(r[n][0]) for r in part)}, {sum(r[n][2] for r in part) / len(part):.0f} ms, {sum(r[n][1] for r in part) / len(part):.0f} tokens" for n in NAMES}, "reachable", sum(sum(r["reachable"]) for r in part))
    return out
