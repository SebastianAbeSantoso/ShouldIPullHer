"""The team board and the legwork around it. Python reads the board and the graph here, never the player's words.

A board is plain JSON: at most two teams of four slots, each with a character, a P rank and a Motive, plus the player's
goal and pull counts. What the player didn't say stays null.
"""
import re

from app.effect_search import ELEMENTS, HELPS_DAMAGE, REACHES, dealt, effects_of, phrase
from app.graph import neighbors

SIZE, SHOWN = 4, 5
SAFE = {"healing", "shield"}
ROLES = ("Striker", "Support", "Healer", "Breaker")
GOALS = {"damage": "damage", "survival": "safety"}


class Facts:
    """The graph by name. Every line keeps the evidence it came from, so an answer can cite it."""

    def __init__(self, index):
        self.graph, self.index = index.graph, index
        nodes = self.graph.nodes(data=True)
        self.chars = {d["name"]: k for k, d in nodes if d["kind"] == "char"}
        self.motives = {d["name"]: k for k, d in nodes if d["kind"] == "motive"}
        self.deals = {n: {e.title() for e in dealt(self.graph, [k])} for n, k in self.chars.items()}
        self.style = {n: self.text("role." + self.graph.nodes[k]["id"]).split(".")[0].split(" is a ")[-1] for n, k in self.chars.items()}
        self.role = {n: s.split()[-1] for n, s in self.style.items()}
        self.gives = {n: {self.graph.nodes[e]["changes"] for _, e, _ in effects_of(self.graph, k)} for n, k in self.chars.items()}

    def get(self, name):
        return self.graph.nodes[self.chars.get(name) or self.motives[name]]

    def ids(self, record):
        return self.index.parents[record].child_ids

    def text(self, record):
        return " ".join(self.index.evidence[i].text for i in self.ids(record))

    def label(self, name):
        return f"{name} ({self.get(name)['attribute']}, {self.style[name]}, {self.get(name)['rarity']}-star)"

    def helped(self, element, members):
        """Which members gain from a bonus. A bonus to one element only helps who deals it."""
        kind = element.strip()
        if kind.lower() in ELEMENTS:
            return [m for m in members if kind.title() in self.deals[m]]
        return [m for m in members if "Resonance" in self.style[m]] if "Resonance" in kind else list(members)

    def lines(self, name, rank, members):
        """What this character does for others at this rank. Locked upgrades are left out, so they can't be mistaken for the base kit."""
        out, others = [], [m for m in members if m != name]
        for part, effect, ids in effects_of(self.graph, self.chars[name]):
            d, needs = self.graph.nodes[effect], int((self.graph.nodes[effect]["needs"] or "P0")[1:])
            if d["receiver"] not in REACHES or needs > (rank or 0):
                continue
            who = self.helped(d["element"], others) if others else ["whoever joins"]
            if not who:
                continue
            where = f"P{needs}" if needs else self.graph.nodes[part]["skill_kind"]
            kind = "damage" if d["changes"] in HELPS_DAMAGE else "safety" if d["changes"] in SAFE else "charge"
            covers = f" | covers {d['element'].strip() or 'every element'}" if kind == "damage" else ""
            everyone = len(who) > 1 and len(who) == len(others)
            out.append(dict(owner=name, ids=list(ids), kind=kind, element=d["element"].strip(), helps=who, where=where,
                            text=f"{name}'s {where}, {phrase(d)}{covers} | helps {'all the others' if everyone else ', '.join(who)}"))
        return sorted(out, key=lambda x: ("damage", "safety", "charge").index(x["kind"]))


def names(team):
    return [s["character"] for s in team["slots"] if s["character"]]


def used(board):
    return {n: team["name"] for team in board["teams"] for n in names(team)}


def rank(board, name):
    for s in [*(s for team in board["teams"] for s in team["slots"]), *board["bench"]]:
        if s["character"] == name:
            return s["rank"]
    return None


def elements(facts, members):
    return sorted({facts.get(n)["attribute"] for n in members})


def problems(board, facts):
    """What makes a board impossible, in words the model can act on."""
    out, seen = [], {}
    for team in board["teams"]:
        if len(team["slots"]) > SIZE:
            out.append(f"The {team['name']} team has more than {SIZE} characters.")
        for s in team["slots"]:
            name = s["character"]
            if name and name in seen:
                out.append(f"{name} is on the board twice ({seen[name]} and {team['name']}). A character can be in one team only.")
            seen[name] = team["name"]
            if s["motive"] and not wears(facts, name, s["motive"]):
                out.append(f"{name} can't use the skill of {s['motive']}, which is for a {facts.get(s['motive'])['character_class']}.")
    return out


def wears(facts, name, motive):
    return bool(name) and facts.get(name)["character_class"] == facts.get(motive)["character_class"]


def team_facts(facts, team):
    """What the team has and lacks, counted by Python so that nobody has to count."""
    members = names(team)
    have, roles = elements(facts, members), [facts.role[m] for m in members]
    parts = [f"{len(have)} different element{'s' * (len(have) != 1)} ({', '.join(have) or 'none'})"
             + (", so the 42.7% final damage bonus for 3 different elements is on" if len(have) > 2 else ", and 3 are needed for the 42.7% final damage bonus")]
    parts += [f"no {r}" for r in ROLES if r not in roles]
    return "; ".join(parts) + "."


def view(board, facts):
    """The board as the model sees it: one line per slot."""
    out = []
    for n, team in enumerate(board["teams"], 1):
        out.append(f"TEAM {n} ({team['name']})")
        for s in team["slots"]:
            if not s["character"]:
                out.append("- open slot")
                continue
            p = f"P{s['rank']}" if s["rank"] is not None else "P rank not said" if s["status"] == "has" else "would arrive at P0"
            out.append(f"- {facts.label(s['character'])}, {p}, {s['status']}" + (f", wears {s['motive']}" if s["motive"] else ""))
        out.append("  " + team_facts(facts, team) if names(team) else "  nobody yet")
    if board["bench"]:
        out.append("The player also has: " + ", ".join(s["character"] + (f" P{s['rank']}" if s["rank"] is not None else "") for s in board["bench"]))
    return "\n".join(out + ["Goal: " + (board["goal"] or "not said")])


def characters(board, facts, t, goal=None, skip=(), role=None):
    """Up to five characters for an open slot in team t, and why the others are not shown. The order is no ranking of strength."""
    team, taken, goal = board["teams"][t], used(board), goal or board["goal_kind"]
    members, has = names(team), {s["character"] for s in board["bench"]}
    missing = [r for r in ROLES if r not in {facts.role[m] for m in members}]
    only = board["only_owned"] and has - set(skip)
    fits, left = [], {}
    for name in facts.chars:
        lines = facts.lines(name, rank(board, name), members)
        why = (f"already in the {taken[name]} team" if name in taken else "the player doesn't have them" if name in board["lacks"]
               else "not in the player's roster" if only and name not in has else
               f"not a {role}" if role and facts.role[name] != role else None)
        if not why and not role:
            useful = [x for x in lines if x["kind"] == GOALS.get(goal, x["kind"])]
            striker = facts.role[name] == "Striker" and "Striker" in missing
            if goal == "stun" and facts.role[name] != "Breaker" or goal in GOALS and not useful and not striker or not (useful or facts.role[name] in missing):
                why = "nothing for this team and goal at the rank they'd have"
        if why:
            left.setdefault(why, []).append(name)
            continue
        fits.append(dict(name=name, has=name in has, rank=rank(board, name), role=facts.role[name], lines=lines, notes=notes(board, facts, t, name),
                         useful=len({m for x in lines if x["kind"] == GOALS.get(goal, "damage") for m in x["helps"]})))
    fits.sort(key=lambda x: (not x["has"], -x["useful"], -facts.get(x["name"])["rarity"], x["name"]))
    every = [x["name"] for x in fits if x["name"] not in skip]
    if goal not in GOALS and not role:
        first = [x for r in missing for x in [x for x in fits if x["role"] == r and x["name"] not in skip][:2 if r == "Striker" else 1]]
        rest = [x for x in fits if x not in first and x["lines"]]
        fits = [x for x in first + rest if x["has"]] + [x for x in first + rest if not x["has"]]
    fits = [x for x in fits if x["name"] not in skip]
    more = [n for n in every if n not in {x["name"] for x in fits[:SHOWN]}]
    if more:
        left["also fit"] = more
    return fits[:SHOWN], left


def notes(board, facts, t, name):
    """What a new member changes for the team as a whole, and whether the other team could use them more."""
    team, out = board["teams"][t], []
    before, after = elements(facts, names(team)), elements(facts, [*names(team), name])
    if len(after) > len(before) and len(after) <= 3:
        out.append(f"brings element {len(after)} of the 3 different ones needed for the 42.7% bonus")
    for other in board["teams"][:t] + board["teams"][t + 1:]:
        if len(names(other)) < SIZE:
            here, there = ({m for x in facts.lines(name, rank(board, name), names(g)) if x["element"].lower() in ELEMENTS for m in x["helps"]} for g in (team, other))
            if there and not here:
                out.append(f"the {other['name']} team also has an open slot, and there {', '.join(sorted(there))} would gain an element bonus from {name}")
    return out


def motives(board, facts, name, stars=None, skip=()):
    """Up to five Motives whose skill this character can use and gets something from."""
    fits, left = [], {}
    worn = {s["motive"] for team in board["teams"] for s in team["slots"] if s["motive"]}
    team = next((names(t) for t in board["teams"] if name in names(t)), [name])
    signature = {d for _, _, b, _ in neighbors(facts.graph, facts.chars[name], "HAS_BUILD") for _, _, d, _ in neighbors(facts.graph, b, "SIGNATURE")}
    helper = facts.role[name] in ("Support", "Healer")
    for title, node in facts.motives.items():
        data = facts.graph.nodes[node]
        effects = [facts.graph.nodes[e] for _, _, e, _ in neighbors(facts.graph, node, "HAS_EFFECT")]
        wasted = [e["element"] for e in effects if e["element"].lower() in ELEMENTS and not facts.helped(e["element"], [name] if e["receiver"] == "self" else team)]
        needs = [w for w, word in (("healing", "heal"), ("shield", "shield")) if any(word in e["trigger"].lower() for e in effects) and w not in facts.gives[name]]
        why = (f"for another Identity than {facts.get(name)['character_class']}" if not wears(facts, name, title) else
               "another rarity" if stars and data["rarity"] != stars else "already worn by someone on the board" if title in worn else
               f"its bonus is for {wasted[0]} damage, which nobody it reaches deals" if wasted else
               f"it needs a {needs[0]} that {name} doesn't give" if needs else None)
        if why:
            left.setdefault(why, []).append(title)
            continue
        text = re.sub(r"^The character using this Motive", name, data["attunements"][0])
        reach = any(e["receiver"] in REACHES for e in effects)
        fits.append(dict(name=title, has=title in board["motives_owned"], stars=data["rarity"], reach=reach, signature=node in signature,
                         notes=[f"the suggested build for {name} names it"] if node in signature else [],
                         lines=[dict(owner=title, ids=list(facts.ids(data["id"])), kind="motive", element="", helps=[name], where="Attunement 1",
                                     text=f"{title}, {data['rarity']}-star, at Attunement 1: {text}")]))
    fits.sort(key=lambda x: (not x["has"], not x["signature"], -x["stars"], x["reach"] != helper, x["name"]))
    fits = [x for x in fits if x["name"] not in skip]
    if fits[SHOWN:]:
        left["also fit"] = [x["name"] for x in fits[SHOWN:]]
    return fits[:SHOWN], left


def pity(board, facts):
    """The pull counts in words. Pulls until pity are never pulls that the player has."""
    want, until, has, out = board["pull_for"], board["pulls_until_pity"], board["pulls_owned"], []
    data = facts.get(want)
    kind = "motive" if want in facts.motives else "character"
    banner = next(n for n, d in facts.graph.nodes(data=True) if d["kind"] == "banner" and d.get("reward_type") == kind and "Limited" in d["name"])
    ids = list(facts.ids(facts.graph.nodes[banner]["id"]))
    if until is not None:
        out.append(f"The next guaranteed five-star is at most {until} more pulls away. That is a distance, not pulls the player has.")
    if has is None:
        out.append("How many pulls the player has saved isn't said, so it's unknown if they can reach the guarantee.")
    elif until is not None:
        out.append(f"The player has {has} pulls saved, " + (f"which is enough for those {until}." if has >= until else f"{until - has} fewer than those {until}, so the guarantee is out of reach for now."))
    else:
        out.append(f"The player has {has} pulls saved. How far they are from pity isn't said.")
    if data["rarity"] < 5:
        out.append(f"{want} is a {data['rarity']}-star, so the five-star guarantee doesn't cover {want}.")
    elif board["guaranteed"] != "yes":
        out.append(f"Whether that five-star is {want} depends on the banner: on the {facts.graph.nodes[banner]['name']} it's the featured {kind}, on a standard banner it can be any five-star.")
    return [dict(owner=want, ids=ids, kind="pity", element="", helps=[], where="", text=x) for x in out]
