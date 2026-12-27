"""v12: Qwen says what the player's numbers count, and Python does the sums.

Limits come from the game's own texts that the writer is about to read, never from how a question is worded. Pembaca angka (one short Qwen
call) runs only when the question holds a number and a limit was found. Penghitung then subtracts, compares and groups, and hands over plain lines.
"""
import json
import re

from app.graph import neighbors

NUMBER = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)(?!\w)")
WITHIN = re.compile(r"Guaranteed ([^.]*?) within (\d+) pulls")
NEEDS = re.compile(r"At (\d+(?:\.\d+)?)(%?) or higher ([A-Z][\w']*(?: [A-Z][\w']*)*)")
HAS, USED, LEFT, OTHER = "has", "already counted", "still missing", "none of these"
MANY = 3

SYSTEM = "You read the numbers in a Silver Palace player's message. Silver Palace is a gacha game. Never answer the player. Reply in JSON only."
ASK = """MESSAGE
{question}

LIMITS from the game's data
{limits}

Go through every number in the MESSAGE. First say in a few words what the player means by it. Then say what it counts:
- "{has}": how much the player or that character has now, like pulls or shots in hand, or the character's stat
- "{used}": pulls that already count toward this guarantee
- "{left}": pulls that are still missing until this guarantee
- "{other}": anything else, or the rules above say that it doesn't count
"who" is the character that the number belongs to, or "player".
"limit" is the number of the LIMITS line that the number is measured against: the same currency, banner or stat. A stat of a character always goes with the line that needs that stat. Write 0 only when no line fits."""


def limits(finder, ids):
    """The limits in these passages: guarantees counted in pulls, and stats that a piece of gear needs."""
    out = []
    for i in ids:
        item = finder.index.evidence[i]
        name = finder.name(finder.holder(finder.nodes[item.record_id])) if hasattr(finder, "holder") else finder.name(finder.nodes[item.record_id])
        for m in WITHIN.finditer(item.text):
            node = finder.nodes[item.record_id]
            rules = [finder.index.evidence[k].text for _, _, rule, _ in neighbors(finder.graph, node, "GOVERNED_BY") for k in finder.text_of(rule)]
            currency = [finder.graph.nodes[c]["name"] for _, _, c, _ in neighbors(finder.graph, node, "USES")]
            out.append(dict(kind="pulls", id=i, name=name, what=m[1], limit=int(m[2]), unit="", stat="pulls", currency=currency[0] if currency else "", rule=" ".join(rules)))
        for m in NEEDS.finditer(item.text):
            out.append(dict(kind="stat", id=i, name=name, what="", limit=float(m[1]), unit=m[2], stat=m[3], currency="", rule=""))
    return out


def told(limit):
    if limit["kind"] == "pulls":
        paid = f", one {limit['currency']} per pull" if limit["currency"] else ""
        return f"{limit['name']}: {limit['what']} guaranteed within {limit['limit']} pulls{paid}." + (f" {limit['rule']}" if limit["rule"] else "")
    return f"{limit['name']}: needs {limit['limit']:g}{limit['unit']} {limit['stat']}"


def groups(found):
    """Limits that ask for the same thing are one line for Qwen, because the player's number belongs to all of them."""
    out = {}
    for limit in found:
        key = ("pulls", limit["currency"] or limit["id"]) if limit["kind"] == "pulls" else ("stat", limit["stat"])
        out.setdefault(key, []).append(limit)
    return list(out.values())


def read_numbers(ask, finder, found):
    """Pembaca angka. ask(system, user, schema) -> dict. Only numbers that really stand in the question count."""
    seen = NUMBER.findall(finder.query)
    if not seen or not found:
        return []
    together = groups(found)
    lines = "\n".join(f"{n}. " + " / ".join(told(x) for x in part) for n, part in enumerate(together, 1))
    people = [finder.name(n) for n in finder.named if finder.graph.nodes[n]["kind"] == "char"]
    row = dict(type="object", additionalProperties=False, required=["number", "means", "counts", "who", "limit"], properties=dict(
        number=dict(type="string", enum=list(dict.fromkeys(seen))), means=dict(type="string"), counts=dict(type="string", enum=[HAS, USED, LEFT, OTHER]),
        who=dict(type="string", enum=["player", *people]), limit=dict(type="integer", enum=list(range(0, len(together) + 1)))))
    schema = dict(type="object", additionalProperties=False, required=["numbers"], properties=dict(numbers=dict(type="array", maxItems=8, items=row)))
    reply = ask(SYSTEM, ASK.format(question=finder.query, limits=lines, has=HAS, used=USED, left=LEFT, other=OTHER), schema)
    return [dict(r, limits=together[r["limit"] - 1]) for r in reply["numbers"] if r["limit"] and r["counts"] != OTHER]


def sums(rows):
    """Penghitung: one line per limit that the player's numbers reach. Two different numbers for the same thing cancel each other out."""
    out, pulls = [], {}
    for r in rows:
        n = float(r["number"])
        if r["limits"][0]["kind"] == "stat":
            if r["counts"] != HAS:
                continue
            for x in r["limits"]:
                gap = n - x["limit"]
                verdict = "meets it" if gap >= 0 else f"is {-gap:g}{x['unit']} short, so that effect stays off"
                out.append(f"[{x['id']}] {r['who'].capitalize() if r['who'] == 'player' else r['who']}: {n:g}{x['unit']} {x['stat']} against the {x['limit']:g}{x['unit']} that {x['name']} needs: {verdict}.")
        else:
            for x in r["limits"]:
                pulls.setdefault(x["id"], (x, {}, len(r["limits"])))[1].setdefault(r["counts"], set()).add(n)
    for x, has, shared in pulls.values():
        if any(len(v) > 1 for v in has.values()) or (shared > 1 and (USED in has or LEFT in has)):
            continue
        have, used, left = (next(iter(has[k])) if k in has else None for k in (HAS, USED, LEFT))
        need = left if left is not None else x["limit"] - (used or 0)
        if need < 0 or (left is not None and used is not None and x["limit"] - used != left):
            continue
        line = f"{x['name']}: guaranteed within {x['limit']} pulls"
        line += f", {used:g} already count, so at most {need:g} more" if used is not None else f", at most {need:g} more" if left is not None else ""
        if have is not None:
            line += f". The player has {have:g}: " + (f"enough for the guarantee, {have - need:g} left over in the worst case" if have >= need else f"{need - have:g} short of the guarantee")
            if used is None and left is None:
                line += ", if no earlier pulls count"
        out.append(f"[{x['id']}] {line}.")
    return list(dict.fromkeys(out))


def team(finder):
    """The named characters grouped by element and by role, when there are enough of them to be a team."""
    chars = [n for n in finder.named if finder.graph.nodes[n]["kind"] == "char"]
    if len(chars) < MANY:
        return []
    out = []
    for label, of in (("Elements", lambda n: finder.graph.nodes[n]["attribute"]), ("Roles", lambda n: finder.facts.style[finder.name(n)].split()[-1])):
        by = {}
        for n in chars:
            by.setdefault(of(n), []).append(finder.name(n))
        out.append(f"{label}: " + "; ".join(f"{k} {len(v)} ({', '.join(v)})" for k, v in sorted(by.items(), key=lambda x: -len(x[1]))) + ".")
    return out


HEAD = "WORKED OUT by code from the game's data and the player's own numbers:"
WORDS = "Lines under WORKED OUT are already calculated and checked. Build the advice on them and never contradict them."


def counted(ask, finder, ids):
    """The lines for the writer, and what Qwen read, for the log."""
    rows = read_numbers(ask, finder, limits(finder, ids))
    return [*sums(rows), *team(finder)], [{k: v for k, v in r.items() if k != "limits"} | dict(of=[x["name"] for x in r["limits"]]) for r in rows]


def block(lines):
    return HEAD + "\n" + "\n".join(lines) if lines else ""
