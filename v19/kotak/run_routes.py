"""v7: how many routes should Python walk, does a check by Qwen help, and are the answers better than with plain RAG?

passages() needs no language model. practice(), checks() and answers() need Qwen on the T4.
"""
import json
import random
import re
import time
from pathlib import Path

from app.answer import Conversation
from app.retrieval import Retrieval, render
from papan.routes import CHECK, GRAPHRAG, ROUTES, Finder, grouped, more_routes, pool, widen
from run_walker import hit

HERE = Path(__file__).parent
OUT = Path("/content/results-routes")
NUMBERS = (3, 5, 6, 8, 10)
RAG, FULL, BOTH, ASKED = "RAG biasa", "FAISS up to the budget", "5 routes + GraphRAG", "5 routes + Qwen check"
SIMPLE = [f"{n} routes" for n in NUMBERS] + [BOTH, ASKED]


def cases(questions):
    known = [c for c in json.loads(Path(questions).read_text("utf8"))["cases"] if "source_groups" in c]
    return known + json.loads((HERE / "cases_routes.json").read_text("utf8"))


def save(name, data):
    OUT.mkdir(exist_ok=True)
    (OUT / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf8")


def full(facts, encoder, question):
    """The control: only the closest passages, but as many as the budget holds. It shows what more text alone brings."""
    r = Finder(facts, encoder, question)
    return r.fill([], [e.id for _, e in r.index.search(encoder, question, len(r.index.evidence))]), r


def passages(facts, encoder, rows):
    out = []
    for case in rows:
        groups, contexts = case["source_groups"], {}
        begin = time.perf_counter()
        finder = Finder(facts, encoder, case["question"])
        ranked = finder.near()
        five = finder.take(pool(finder, ranked))[0]
        ms = round(1000 * (time.perf_counter() - begin))
        steps = {0: [e.id for e in finder.select()]}
        for n in range(1, max(NUMBERS) + 1):
            steps[n] = finder.take(ranked[:n])[0]
        assert steps[ROUTES] == five
        contexts[RAG] = steps[0]
        contexts[FULL] = full(facts, encoder, case["question"])[0]
        contexts.update({f"{n} routes": steps[n] for n in NUMBERS})
        contexts[BOTH] = finder.take(pool(finder, ranked, plain=True))[0]
        ok = lambda ids: [hit(ids, g) for g in groups]
        need = lambda ids: sum(any(hit([i], g) for g in groups) for i in ids)
        added = [dict(route=n, passages=len(set(steps[n]) - set(steps[n - 1])), out=len(set(steps[n - 1]) - set(steps[n])), needed=need(set(steps[n]) - set(steps[n - 1]))) for n in range(1, len(steps))]
        places = [[n for n, t in enumerate(ranked, 1) if hit(finder.found[t], g)] for g in groups]
        out.append(dict(id=case["id"], ms=ms, routes=len(ranked), places=places, found={k: ok(v) for k, v in contexts.items()}, tokens={k: finder.cost(v) for k, v in contexts.items()},
                        size={k: len(v) for k, v in contexts.items()}, added=added, steps=[ok(steps[n]) for n in steps], ids=contexts, ranked=ranked[:12], starts=finder.starts))
        r = out[-1]
        print(r["id"], *["".join("Y" if x else "-" for x in r["found"][k]) + f" {r['tokens'][k]}t |" for k in contexts], "right route at", [p[:3] for p in places], "of", len(ranked), f"{ms}ms")
    save("passages", out)
    table(out)
    return out


def table(out):
    fact, new = [r for r in out if r["id"][0] != "N"], [r for r in out if r["id"][0] == "N"]
    for k in out[0]["found"]:
        part = lambda rows: f"{sum(sum(r['found'][k]) for r in rows)}/{sum(len(r['found'][k]) for r in rows)}"
        print("TABLE", k, "| factual passages", part(fact), "| new passages", part(new), "| new questions whole", sum(all(r["found"][k]) for r in new), "of", len(new),
              "| tokens factual", round(sum(r["tokens"][k] for r in fact) / len(fact)), "new", round(sum(r["tokens"][k] for r in new) / len(new)), "| passages new", round(sum(r["size"][k] for r in new) / len(new), 1))
    for name, rows in (("factual", fact), ("new", new)):
        for n in range(1, max(NUMBERS) + 1):
            a = [r["added"][n - 1] for r in rows if n <= r["routes"]]
            lost = [r["id"] for r in rows if any(x and not y for x, y in zip(r["steps"][n - 1], r["steps"][n]))] if n else []
            print("ROUTE", name, n, "new passages", round(sum(x["passages"] for x in a) / len(a), 1), "needed", sum(x["needed"] for x in a), "pushed out", sum(x["out"] for x in a), "needed pushed out in", lost)


def practice(facts, encoder, ask, calls):
    """Which wording decides best? Each practice question as it is, and once more with the route to its answer held back."""
    situations = []
    for case in json.loads((HERE / "cases_modes_dev.json").read_text("utf8")):
        groups = case["source_groups"]
        finder = Finder(facts, encoder, case["question"])
        ranked = finder.near()
        chosen = ranked[:ROUTES]
        ids = finder.take(chosen)[0]
        situations.append((case["id"], finder, chosen, ids, ranked, groups))
        if all(hit(ids, g) for g in groups) and not all(hit([e.id for e in finder.select()], g) for g in groups):
            others = [t for t in ranked if not any(hit(finder.found[t], g) for g in groups)][:ROUTES]
            ids = finder.take(others)[0]
            if not all(hit(ids, g) for g in groups):
                situations.append((case["id"] + " held back", finder, others, ids, ranked, groups))
    result = {}
    for form in CHECK:
        log = []
        for name, finder, chosen, ids, ranked, groups in situations:
            missing = not all(hit(ids, g) for g in groups)
            rest = [t for t in ranked if t not in chosen]
            more, reply = more_routes(ask, finder, ids, rest, form)
            leads = any(hit(finder.found[t], g) for t in more for g in groups)
            log.append(dict(id=name, missing=missing, asked=bool(more), leads=leads, reply=reply, seconds=calls[-1]["seconds"] if rest else 0))
        whole, gone = [x for x in log if not x["missing"]], [x for x in log if x["missing"]]
        result[form] = dict(right=sum(x["missing"] == x["asked"] for x in log), of=len(log), needless=sum(x["asked"] for x in whole), whole=len(whole), stopped=sum(not x["asked"] for x in gone), gone=len(gone),
                            leads=sum(x["leads"] for x in gone), seconds=round(sum(x["seconds"] for x in log) / len(log), 2), log=log)
        print("PRACTICE", form, {k: v for k, v in result[form].items() if k != "log"})
        print("  ", " ".join(f"{x['id']}{'(gap)' if x['missing'] else ''}:{'more' if x['asked'] else 'stop'}" for x in log))
        save("practice", result)
    best = min(CHECK, key=lambda f: (-result[f]["right"], result[f]["needless"], list(CHECK).index(f)))
    print("FROZEN", best)
    return best


def checks(facts, encoder, rows, ask, calls, form, name="checks"):
    out = []
    for case in rows:
        groups = case["source_groups"]
        begin = time.perf_counter()
        finder = Finder(facts, encoder, case["question"])
        ranked = finder.near()
        chosen = ranked[:ROUTES]
        before = finder.take(chosen)[0]
        more, reply = more_routes(ask, finder, before, ranked[ROUTES:], form)
        ids = widen(finder, chosen, more) if more else before
        out.append(dict(id=case["id"], before=[hit(before, g) for g in groups], found=[hit(ids, g) for g in groups], more=more, reply=reply, seconds=round(time.perf_counter() - begin, 2), tokens=finder.cost(ids), ids=ids))
        r = out[-1]
        print("CHECK", r["id"], "before", r["before"], "after", r["found"], "asked", more, reply.get("missing", ""), f"{r['seconds']}s {r['tokens']}t")
        save(name, out)
    fact, new = [r for r in out if r["id"][0] not in "NW"], [r for r in out if r["id"][0] == "N"]
    if fact:
        print("SUM check | factual passages", sum(sum(r["found"]) for r in fact), "new whole", sum(all(r["found"]) for r in new), "| asked more on factual", [r["id"] for r in fact if r["more"]], "new", [r["id"] for r in new if r["more"]],
              "| gained", [r["id"] for r in out if sum(r["found"]) > sum(r["before"])], "lost", [r["id"] for r in out if sum(r["found"]) < sum(r["before"])], "| mean s", round(sum(r["seconds"] for r in out) / len(out), 2), "max", max(r["seconds"] for r in out))
    return out


def choose(out, checked):
    """The variant to compare with five routes, from the rule written before the run: more new questions whole, then the simplest."""
    new = [r for r in out if r["id"][0] == "N"]
    whole = {k: sum(all(r["found"][k]) for r in new) for k in SIMPLE[:-1]}
    if checked:
        whole[ASKED] = sum(all(r["found"]) for r in checked if r["id"][0] == "N")
    base = whole[f"{ROUTES} routes"]
    two = [k for k in SIMPLE if whole.get(k, 0) >= base + 2]
    one = [k for k in SIMPLE if whole.get(k, 0) == max(whole.values()) > base]
    print("CHOOSE", whole, "->", (two or one or [None])[0])
    return (two or one or [None])[0]


def info_for(finder, question, items, text):
    """What the original's writer expects, with the passages in the given form."""
    return dict(question=question, effective_question=question, previous_topic="", retrieval_query=question, psyche=dict(finder.levels), pull=False, support_only=finder.support_only, trace=[],
                sources={e.id: e.source for e in items}, context=text, psyche_details=finder.psyche)


def write_one(chat, info, case_id, name):
    begin = time.perf_counter()
    try:
        chat.generate(info, evaluate=True, max_tokens=2048)
    except ValueError as exc:
        info["answer"] = f"(no answer: {exc})"
    seconds = round(time.perf_counter() - begin, 1)
    print("ANSWER", name, case_id, f"{seconds}s", info.get("citation_status"))
    return dict(id=case_id, variant=name, answer=info["answer"], citation=info.get("citation_status"), seconds=seconds, passages=len(info["sources"]))


def answers(facts, encoder, rows, contexts, client, name):
    """Qwen writes with the original's prompt and the original's test settings. contexts is {id: evidence ids}."""
    chat, out = Conversation(facts.index, encoder, "2026-12-22", client=client), []
    for case in rows:
        finder = Finder(facts, encoder, case["question"])
        ids = contexts[case["id"]]
        items = [facts.index.evidence[i] for i in (ids if name == RAG else grouped(finder, ids))]
        out.append(write_one(chat, info_for(finder, case["question"], items, render(items)), case["id"], name))
        save("answers-" + re.sub(r"\W+", "-", name), out)
    return out


def mixed(rows, sets, seed=29):
    """One list without variant names for grading, and the key beside it."""
    strip_ids = lambda text: re.sub(r"\s*\[[^\[\]\n]+\]", "", text).strip()
    by = {c["id"]: c for c in rows}
    everything = [a for part in sets for a in part]
    random.Random(seed).shuffle(everything)
    blind = [dict(row=f"R{n:03d}", case=a["id"], question=by[a["id"]]["question"], reference=by[a["id"]].get("reference", ""), answer=strip_ids(a["answer"])) for n, a in enumerate(everything, 1)]
    save("blind", blind)
    save("key", [dict(row=f"R{n:03d}", case=a["id"], variant=a["variant"], seconds=a["seconds"], citation=a["citation"]) for n, a in enumerate(everything, 1)])
    return blind
