from dataclasses import replace

from .graph import neighbors
from .intent import attunements


def assemble(r, plan):
    if plan.intent == "lookup":
        return None
    graph = r.graph
    state = plan.player_state
    chars = ["char:" + x for x in plan.entities if "char:" + x in graph]
    motives = ["motive:" + x for x in plan.entities if "motive:" + x in graph]
    groups = {}
    details = {}
    ranks = attunements(r.query)

    def add(node, priority, path=None):
        rid = graph.nodes[node].get("id")
        if rid not in r.index.parents:
            return
        ids = r.index.parents[rid].child_ids
        if r.eligible_group(ids):
            groups[ids] = max(priority, groups.get(ids, 0))
            for key in ids:
                r.origins[key].append(path or node)

    def base(node, skills):
        cid = graph.nodes[node]["id"]
        add(node, 5)
        for _, rel, child, _ in neighbors(graph, node):
            if rel == "HAS_ROLE":
                add(child, 9)
            if rel == "HAS_SKILL" and child.split(".")[-1] in skills:
                add(child, 7)
            if rel == "HAS_PSYCHE" and graph.nodes[child]["level"] <= r.levels.get(cid, 0):
                add(child, 10)

    def upgrade(node):
        cid = graph.nodes[node]["id"]
        current = state.owned.get(cid)
        if current is None:
            if cid in state.owned:
                return dict(status="owned", current=None)
            return dict(status="ownership unknown", if_new="P0")
        if current == 6:
            return dict(status="owned", current="P6", next_rank=None)
        for _, _, child, _ in neighbors(graph, node, "HAS_PSYCHE"):
            if graph.nodes[child]["level"] == current + 1:
                add(child, 13)
                return dict(status="owned", current=f"P{current}", next_rank=f"P{current+1}",
                            upgrade_record=graph.nodes[child]["id"])
        return dict(status="upgrade unavailable")

    def gear(nodes, wearers):
        matches = {}
        for node in nodes:
            if not r.allowed(node):
                continue
            item = graph.nodes[node]
            compatible = [graph.nodes[c]["id"] for c in wearers
                          if graph.nodes[c]["character_class"] == item["character_class"]]
            if plan.intent in ("team_build", "motive_choice") and not compatible:
                continue
            add(node, 11)
            matches[item["id"]] = compatible
        if matches:
            if "rule:motive-identity" in graph:
                add("rule:motive-identity", 12)
            details["matching_wearers"] = matches

    if plan.intent == "selector_choice":
        candidates, rewards = {}, []
        if not r.events:
            return None
        for event in r.events:
            for _, _, pool, _ in neighbors(graph, event, "HAS_SELECTOR"):
                add(pool, 15)
                for _, rel, node, _ in neighbors(graph, pool):
                    if rel == "ELIGIBLE_CHARACTER":
                        candidates[graph.nodes[node]["id"]] = upgrade(node)
                        base(node, {"passive"})
                    elif rel == "ELIGIBLE_MOTIVE":
                        rewards.append(node)
        for node in chars:
            base(node, {"passive"})
        details["selector_candidates"] = candidates
        gear(rewards, chars)

    elif plan.intent == "pull_decision":
        reward = plan.subject.type if plan.subject.type == "motive" else "character"
        details["reward_type"] = reward
        for node in chars:
            base(node, {"skill", "passive"})
        if reward == "motive":
            r.pull = False
            gear(motives, chars)
        elif "char:" + plan.subject.name in chars:
            details["acquisition"] = upgrade("char:" + plan.subject.name)
        banners = [n for n, d in graph.nodes(data=True)
                   if d.get("reward_type") == reward and d["kind"] == "banner"]
        named = [n for n in banners if graph.nodes[n]["name"].lower().removesuffix(" banner") in r.query.lower()]
        for banner in named or banners:
            add(banner, 12)
            for _, _, rule, _ in neighbors(graph, banner, "GOVERNED_BY"):
                add(rule, 12)
        details["active_banner"] = graph.nodes[named[0]]["name"] if len(named) == 1 else None

    elif plan.intent == "team_build" and chars:
        for node in chars:
            base(node, {"passive"})
            for _, _, skill, ids in neighbors(graph, node, "HAS_SKILL"):
                for _, _, element, _ in neighbors(graph, skill, "DEALS"):
                    add(skill, 4)
                    for typ in (element, "element:general"):
                        if typ not in graph:
                            continue
                        for donor, _, _, _ in neighbors(graph, typ, "BOOSTS_TEAM", True):
                            data = graph.nodes[donor]
                            owner = data.get("character_id")
                            if not owner or "char:" + owner in chars or not r.allowed(donor):
                                continue
                            target = element if typ == element else f"{element} (umum) {typ}"
                            add(donor, (11 if data["kind"] == "skill" else 8) + int(typ == element),
                                f"{skill} DEALS {target} <- BOOSTS_TEAM {donor}")
                            if "role:" + owner in graph:
                                add("role:" + owner, 3)
        gear(motives, chars)

    elif plan.intent == "motive_choice" and chars:
        focus = "char:" + plan.subject.name
        wearers = [focus] if focus in chars else chars
        choices = []
        for node in wearers:
            base(node, {"skill", "passive", "tactical"})
            for _, _, identity, _ in neighbors(graph, node, "HAS_CLASS"):
                choices.extend(m for m, _, _, _ in neighbors(graph, identity, "HAS_CLASS", True, kind="motive"))
        gear(motives or choices, wearers)
        details["requested_rarity"] = r.rarity
        if not details.get("matching_wearers"):
            plan.unknowns.append("matching Motive candidates")
    elif plan.intent == "attunement_compare" and motives:
        for node in motives:
            add(node, 10)
    elif plan.intent == "damage_compare" and chars:
        for node in chars:
            base(node, {"skill", "passive", "ultimate"})
        details["damage_measurements"] = None
    else:
        return None

    if not groups:
        return None
    r.groups = groups
    items = r.select()
    if ranks:
        for n, item in enumerate(items):
            data = graph.nodes[r.nodes[item.record_id]]
            if data["kind"] == "motive" and data.get("attunements"):
                title = item.title.split(" | Reference stats")[0]
                effects = data["attunements"]
                text = "\n".join(f"Attunement {rank}: {effects[rank-1]}" for rank in ranks)
                items[n] = replace(item, title=title, text=text)
        details["attunements"] = ranks
    retained = {item.record_id for item in items}
    if "matching_wearers" in details:
        details["matching_wearers"] = {m: c for m, c in details["matching_wearers"].items() if m in retained}
    for row in [*details.get("selector_candidates", {}).values(), details.get("acquisition", {})]:
        if row.get("upgrade_record") not in retained:
            row.pop("upgrade_record", None)
    result = r.result(items)
    result["details"] = details
    return result
