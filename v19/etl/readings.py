"""The team effects: raw model replies in, the settled effects file out. No model is called here.

Every reply is parsed again from its saved text and checked by code, then the two readings are compared.
Where they differ, inputs/overrides.json has to say which one is used. A difference without an entry stops the build."""
import hashlib
import json
import re
from collections import Counter

BASE, SECOND, THIRD = "qwen3.5-9b", "qwen4-35b", "nemotron-120b"
SETTLE = ("overrides", "vote", SECOND)
ELEMENTS = "Ignis Fulmen Glacies Gravitas Radiatio Alba Ferrugo Physical".split()


def descriptions(tables):
    """The 291 texts that a model reads: id, title, text and the upgrade it needs. The upgrade comes from the catalog."""
    owner = {c["id"]: c["name"] for c in tables["characters"]}
    for s in tables["skills"]:
        yield s["id"], f"{owner[s['character_id']]}, {s['kind']}: {s['name']}", s["note"], ""
    for p in tables["psyche"]:
        yield p["id"], f"{owner[p['character_id']]}, Psyche upgrade: {p['name']}", p["note"], f"P{p['level']}"
    for m in tables["motives"]:
        yield m["id"], f"{m['name']}, an item worn by one character", m["effect"], "matching wearer"


def flat(text):
    return re.sub(r"\s+", " ", str(text).translate(str.maketrans("\u2019\u2018\u201c\u201d", "''\"\""))).strip()


def numbers(text):
    return re.findall(r"\d+(?:\.\d+)?", text)


def problems(effect, text):
    """Are the quote and the numbers really in the text? This does not judge the meaning."""
    body, found = flat(text), []
    quotes = [flat(q) for q in effect.get("quotes") or []]
    if not quotes or any(not q or q not in body for q in quotes):
        found.append("quote not in the text")
    for name in ("amount", "duration", "stacks"):
        if set(numbers(flat(effect.get(name, "")))) - set(numbers(" ".join(quotes))):
            found.append(f"{name} not in the quotes")
    return found


def parse(reply, text):
    effects = json.loads(reply[reply.index("{"):reply.rindex("}") + 1])["effects"]
    return [dict(e, problems=problems(e, text)) for e in effects]


def reading(saved, tables, only=None):
    """{text id: effects}, from the raw replies. The parsed copy saved beside them has to say the same. None: no valid reply."""
    out = {}
    for rid, title, text, needs in descriptions(tables):
        if only is not None and rid not in only:
            continue
        row = saved["records"][rid]
        if only is not None and "effects" not in row:
            out[rid] = None
            continue
        out[rid] = parse(row["raw"][-1], text)
        if (row["title"], row["needs"], row["effects"]) != (title, needs, out[rid]):
            raise ValueError(f"{saved['model']}, {rid}: the raw reply and the saved effects differ")
    if only is None and set(out) != set(saved["records"]):
        raise ValueError(f"{saved['model']}: other texts than the catalog's")
    return out


def key(effect):
    """What has to be equal for two readings to agree: receiver, what changes, direction, element, first number."""
    element = effect["element"].strip()
    element = element if element in ELEMENTS or element.split()[:1] in (["Skill"], ["Resonance"]) else ""
    return effect["receiver"], effect["changes"], effect["direction"], element, (numbers(effect["amount"]) or [""])[0]


def for_others(effects):
    return [e for e in effects if e["receiver"] != "self"]


def differ(a, b):
    return Counter(map(key, for_others(a))) != Counter(map(key, for_others(b)))


def settle(first, second, entry):
    """One override: which reading, minus the dropped effects, plus the ones written by hand."""
    if entry["use"] == "by hand":
        return [e for e in second if e["receiver"] == "self"] + entry["effects_by_hand"]
    chosen = {BASE: first, SECOND: second}[entry["use"]]
    return [e for n, e in enumerate(chosen, 1) if n not in entry.get("drop", [])]


def spots(effects, text):
    """The places in the text that these quotes cover."""
    body = flat(text)
    return [[(body.index(q), body.index(q) + len(q)) for q in map(flat, e["quotes"])] for e in effects]


def vote(readings_, text):
    """RULE_120B.md, points 1 to 5. readings_: the three effect lists, in the order 9B, 35B, 120B."""
    ballots = [[e for e in for_others(r) if not e["problems"]] for r in readings_]
    keep, left = [], []
    counts = [Counter(map(key, b)) for b in ballots]
    wins = Counter({k: sorted(c[k] for c in counts)[1] for k in set().union(*counts)})
    for model in (1, 0, 2):
        used = Counter()
        for e in ballots[model]:
            k = key(e)
            used[k] += 1
            if used[k] > wins[k]:
                left.append((model, e))
            elif used[k] > Counter(map(key, (x for _, x in keep)))[k]:
                keep.append((model, e))
    where = spots([e for _, e in left], text)
    groups = []
    for n, places in enumerate(where):
        touching = [g for g in groups if any(a < d and c < b for m in g for a, b in where[m] for c, d in places)]
        groups = [g for g in groups if g not in touching] + [sorted([n, *(m for g in touching for m in g)])]
    for g in groups:
        if len({left[n][0] for n in g}) > 1:
            keep += [left[n] for n in g if left[n][0] == 1]
    chosen = [id(e) for _, e in keep]
    second = [e for e in readings_[1] if e["receiver"] == "self" or id(e) in chosen]
    return second + [e for model, e in keep if model != 1]


def merge(saved, tables, overrides, how="overrides"):
    """The effects file. Also returns the counts for the report of the build."""
    catalog = hashlib.sha256(b"".join(("".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in tables[n])).encode()
                                      for n in ("skills", "psyche", "motives"))).hexdigest()
    for s in saved.values():
        if s["catalog_sha256"] != catalog:
            raise ValueError(f"{s['model']} read other texts than this catalog's")
    first, second = (reading(saved[n], tables) for n in (BASE, SECOND))
    differing = [r for r in first if differ(first[r], second[r])]
    label, settled = f"{saved[BASE]['model']}, differences with {saved[SECOND]['model']} settled by ", {}
    if how == "overrides":
        entries = {e["record"]: e for e in overrides["texts"]}
        open_ = [r for r in differing if r not in entries]
        if open_:
            raise ValueError(f"The readings differ and inputs/overrides.json has no entry: {open_}")
        settled, label = {r: settle(first[r], second[r], e) for r, e in entries.items()}, overrides["label"]
        use = dict(Counter(e["use"] for e in entries.values()))
    elif how == "vote":
        third, texts = reading(saved[THIRD], tables, differing), {rid: text for rid, _, text, _ in descriptions(tables)}
        settled = {r: vote((first[r], second[r], third[r]), texts[r]) if third[r] is not None else second[r] for r in differing}
        label += f"the vote of {saved[THIRD]['model']}"
        use = dict(voted=sum(third[r] is not None for r in differing), no_valid_reply=sum(third[r] is None for r in differing))
    elif how == SECOND:
        settled, label = {r: second[r] for r in differing}, label + "taking the latter"
        use = {SECOND: len(differing)}
    else:
        raise ValueError(f"Unknown setting: {how}")
    records = {rid: dict(title=row["title"], needs=row["needs"], effects=settled.get(rid, first[rid])) for rid, row in saved[BASE]["records"].items()}
    out = {**saved[BASE], "records": records, "model": label, "reviewed": list(settled)}
    counts = dict(texts=len(records), effects_first=sum(map(len, first.values())), effects_second=sum(map(len, second.values())),
                  texts_that_differ=len(differing), settled=len(settled), settled_by=how, use=use,
                  effects=sum(len(r["effects"]) for r in records.values()),
                  effects_for_others=sum(len(for_others(r["effects"])) for r in records.values()),
                  left_out_by_the_check=sum(bool(e["problems"]) for r in records.values() for e in r["effects"]))
    return out, counts
