"""Lets the search follow the extracted effects, and turns them into short lines for the writer.

prepare() wraps assemble() for team questions, the only route in ROUTES:
1. It walks the graph from the characters in the question to every effect that can reach them.
2. It prints each effect once, under its owner, with the upgrade it needs next to it and whether the player has that upgrade.
3. The passages keep the rest of the same token budget. A passage that a line already covers gives up its place.
"""
import re
from collections import defaultdict

from .assembly import assemble
from .graph import neighbors

REACHES = {"whole team": "whole team", "teammates except self": "the other teammates", "one teammate": "one teammate", "enemies": "enemies"}
HELPS_DAMAGE = {"damage dealt", "ATK", "CRIT", "damage taken", "resistance", "DEF", "Resonance"}
TEAM_RULES = "topic:team-rules"
ROUTES = ("team_build",)
LINE_SHARE = {"team_build": 0.7}


def link_team_rules(graph, rules):
    """The rules on team size and team make-up exist as records but no link leads to them. This adds the links."""
    graph.add_node(TEAM_RULES, kind="topic", name="Team rules")
    for rule in rules:
        if "rule:" + rule in graph:
            graph.add_edge(TEAM_RULES, "rule:" + rule, relation="HAS_RULE",
                           evidence=[e for _, _, _, ids in neighbors(graph, "rule:" + rule, "HAS_RULE", True) for e in ids])


def effects_of(graph, char):
    for relation in ("HAS_SKILL", "HAS_PSYCHE"):
        for _, _, part, _ in neighbors(graph, char, relation):
            for _, _, effect, ids in neighbors(graph, part, "HAS_EFFECT"):
                yield part, effect, ids


def dealt(graph, chars):
    return {t.split(":")[1] for c in chars for _, _, part, _ in neighbors(graph, c, "HAS_SKILL") for _, _, t, _ in neighbors(graph, part, "DEALS")}


def reaches(effect, elements):
    element = effect["element"].strip().lower()
    return effect["receiver"] in REACHES and (element not in ELEMENTS or element in elements)


ELEMENTS = "alba ferrugo fulmen glacies gravitas ignis radiatio".split()


def words(text):
    return set(re.findall(r"[a-z]{3,}", text.lower()))


def phrase(d):
    """The game's own sentence, with who gets it. The trigger is added only where the sentence leaves it out."""
    quote = " ".join(q.strip() for q in d["quotes"])
    trigger = d["trigger"].strip()
    if trigger and len(words(trigger) - words(quote)) * 2 > len(words(trigger)):
        quote += f" (when: {trigger[:140]})"
    return f"{REACHES[d['receiver']]}: {quote}"


def state(char, needs, levels, owned):
    """What the player can use today, worked out from the graph's level and the player's rank."""
    if not needs:
        return "works at P0"
    rank = levels.get(char, owned.get(char))
    if rank is None:
        return f"NEEDS {needs}, not in the base kit"
    return f"needs {needs}, the player has P{rank}, " + ("so it works" if rank >= int(needs[1:]) else "so it does NOT work yet")


def candidates(r, plan):
    graph = r.graph
    named = ["char:" + x for x in plan.entities if "char:" + x in graph]
    if plan.intent == "team_build":
        return named, [n for n, d in graph.nodes(data=True) if d["kind"] == "char" and n not in named]
    if plan.intent == "selector_choice":
        offered = [t for e in r.events for _, _, pool, _ in neighbors(graph, e, "HAS_SELECTOR") for _, _, t, _ in neighbors(graph, pool, "ELIGIBLE_CHARACTER")]
        return named, [c for c in offered if c not in named]
    return named, []


def worth(plan, char, level, levels):
    """Ranks that can matter here: what the player has, plus the next copy when one is on offer. A new character arrives at P0."""
    rank = levels.get(char, plan.player_state.owned.get(char))
    if plan.intent in ("selector_choice", "pull_decision"):
        on_offer = plan.intent == "selector_choice" or char == plan.subject.name
        return level <= (0 if rank is None else rank + on_offer)
    return rank is None or level <= rank


def cards(r, plan):
    """One block per character: name, element, role, then the effects that others get."""
    graph, owned = r.graph, plan.player_state.owned
    named, others = candidates(r, plan)
    elements = dealt(graph, named)
    rows = []
    for char in [*named, *others]:
        data = graph.nodes[char]
        lines = []
        for part, effect, ids in effects_of(graph, char):
            d = graph.nodes[effect]
            if not reaches(d, elements | dealt(graph, [char])) or (char in others and not reaches(d, elements)):
                continue
            if plan.intent == "team_build" and char in others and d["changes"] not in HELPS_DAMAGE:
                continue
            needs = d["needs"] if re.fullmatch(r"P[1-6]", d["needs"] or "") else ""
            if needs and not worth(plan, data["id"], int(needs[1:]), r.levels):
                continue
            lines.append(dict(record=graph.nodes[part]["id"], ids=list(ids), needs=needs, path=f"{char} > {part} HAS_EFFECT {effect}",
                              text=f"{state(data['id'], needs, r.levels, owned)}; {phrase(d)}"))
        if lines or char in named or plan.intent == "selector_choice":
            role = next((graph.nodes[t] for _, _, t, _ in neighbors(graph, char, "HAS_ROLE")), None)
            rows.append(dict(char=char, name=data["name"], named=char in named, element=data.get("attribute", ""),
                             role=role, lines=sorted(lines, key=lambda x: x["needs"])))
    return rows


def show(rows, plan):
    """A character without lines still counts for the team: the header gives their element and role."""
    return [x for x in rows if x["lines"] or x["named"] or plan.intent == "selector_choice"]


def size(r, rows):
    """Tokens of the lines, with one spare per line because the numbers are filled in later."""
    return r.count(render(rows)) + sum(len(row["lines"]) for row in rows)


def render(rows, number=lambda key: key):
    out = []
    for row in rows:
        role = f" [{number(row['role_source'])}]" if row.get("role_source") else ""
        out.append(f"{row['name']} ({row['label']}){role}" + (" (named by the player)" if row["named"] else ""))
        out += [f"[{number(x['ids'][0])}] {x['text']}" for x in row["lines"]]
    return "\n".join(out)


def prepare(r, plan):
    """The recipe of assemble() plus effect lines, inside the same budget."""
    graph = r.graph
    rows = cards(r, plan)
    for row in rows:
        text = r.index.parents[row["role"]["id"]].child_ids if row["role"] else ()
        role = r.index.evidence[text[0]].text.split(".")[0].split(" is a ")[-1].split(" is an ")[-1] if text else ""
        row["role_source"] = text[0] if text else ""
        row["label"] = ", ".join(x for x in (row["element"], role) if x)
    budget, limit = r.budget, int(r.budget * LINE_SHARE.get(plan.intent, 0.6))
    kept = [dict(row, lines=[]) for row in rows]
    queue = sorted(((not row["named"], bool(x["needs"]), x["needs"], n, m) for n, row in enumerate(rows) for m, x in enumerate(row["lines"])))
    for _, _, _, n, m in queue:
        kept[n]["lines"].append(rows[n]["lines"][m])
        if size(r, show(kept, plan)) > limit:
            kept[n]["lines"].pop()
    kept = [dict(k, lines=sorted(k["lines"], key=lambda x: x["needs"])) for k in show(kept, plan)]
    covered = {x["record"] for k in kept for x in k["lines"] if not k["named"]}
    covered |= {row["role"]["id"] for row in rows if row["role"]}
    if plan.intent == "team_build":
        covered |= {graph.nodes[p]["id"] for row in rows if not row["named"] for rel in ("HAS_SKILL", "HAS_PSYCHE")
                    for _, _, p, _ in neighbors(graph, row["char"], rel)}
    r.budget = budget - size(r, kept) - 1
    add = r.eligible_group
    r.eligible_group = lambda ids: add(ids) and not all(r.index.evidence[i].record_id in covered for i in ids)
    extra = rules(r, plan)
    keep = r.select

    def select():
        for ids, path in extra:
            r.groups[ids] = 14
            for key in ids:
                r.origins[key].append(path)
        return keep()
    r.select = select
    result = assemble(r, plan)
    r.budget, r.eligible_group, r.select = budget, add, keep
    if result is None:
        return None
    wearers = result.get("details", {}).get("matching_wearers")
    if wearers and plan.intent == "selector_choice":
        for motive, fits in wearers.items():
            kind = graph.nodes["motive:" + motive]["character_class"] if "motive:" + motive in graph else graph.nodes[r.nodes[motive]]["character_class"]
            fits.extend(graph.nodes[row["char"]]["id"] for row in rows
                        if graph.nodes[row["char"]]["character_class"] == kind and graph.nodes[row["char"]]["id"] not in fits)
    return writer_view(r, result, kept)


def writer_view(r, result, rows):
    """Numbers every source once, lines first, and puts lines and passages into one text for the writer."""
    first = [i for row in rows for i in [row["role_source"], *(x["ids"][0] for x in row["lines"])] if i]
    shown = {e["id"]: e for e in result["evidence"]}
    number = {key: n for n, key in enumerate(dict.fromkeys([*first, *shown]), 1)}
    parts = [f"[{number[key]}] {e['title']}\n{e['text']}" for key, e in shown.items()]
    if rows:
        parts.insert(0, "Effects that others receive, per character:\n" + render(rows, number.get))
    lines = {x["ids"][0]: x["path"] for row in rows for x in row["lines"]}
    result["evidence"] = [shown.get(key) or dict(id=key, text=r.index.evidence[key].text, title=r.index.evidence[key].title,
                                                 source=r.index.evidence[key].source, paths=[lines.get(key, "HAS_ROLE")]) for key in number]
    result.update(context="\n\n".join(parts), tokens=result["tokens"] + size(r, rows) + 1, budget=r.budget)
    return result


def rules(r, plan):
    """Follow links that exist but that the fixed routes never open: role to its style rule, element to its Resonance."""
    graph, found = r.graph, {}

    def take(node, path):
        rid = graph.nodes[node]["id"]
        if rid in r.index.parents:
            found.setdefault(r.index.parents[rid].child_ids, path)
    if plan.intent in ("motive_choice", "damage_compare"):
        for x in plan.entities:
            char = "char:" + x
            if char not in graph:
                continue
            for _, _, role, _ in neighbors(graph, char, "HAS_ROLE"):
                for _, _, rule, _ in neighbors(graph, role, "GOVERNED_BY"):
                    take(rule, f"{char} HAS_ROLE {role} GOVERNED_BY {rule}")
            for _, _, element, _ in neighbors(graph, char, "HAS_ELEMENT"):
                for _, _, res, _ in neighbors(graph, element, "HAS_RESONANCE"):
                    take(res, f"{char} HAS_ELEMENT {element} HAS_RESONANCE {res}")
    if plan.intent in ("team_build", "selector_choice", "pull_decision") and TEAM_RULES in graph and len(plan.entities) > 1:
        for _, _, rule, _ in neighbors(graph, TEAM_RULES, "HAS_RULE"):
            take(rule, f"{TEAM_RULES} HAS_RULE {rule}")
    return found.items()
