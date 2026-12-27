import json
import re
from difflib import get_close_matches
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .retrieval import progression
from .graph import character_ids

Intent = Literal["selector_choice", "pull_decision", "team_build", "damage_compare",
                 "attunement_compare", "motive_choice", "lookup"]


class Extraction(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    owned: list[str] = Field(max_length=12)
    planned: list[str] = Field(max_length=6)
    goal: str = Field(max_length=140)
    subject: str = Field(max_length=80)
    entities: list[str] = Field(max_length=16)


class PlayerState(BaseModel):
    owned: dict[str, int | None]
    planned: list[str]
    goal: str
    assume_fully_built: bool
    pulls_available: int | None = None
    distance_to_pity: int | None = None


class Subject(BaseModel):
    type: Literal["selector", "character", "motive", "topic"]
    name: str


class Plan(BaseModel):
    intent: Intent
    player_state: PlayerState
    subject: Subject
    entities: list[str]
    unknowns: list[str]
    extraction_status: Literal["valid", "retried", "fallback"] = "valid"


SYSTEM = """Extract only player facts from the question. Never recommend or answer.
owned and planned are lists of character names with no ranks. Only list characters the player
says they have or on their current team. A comparison, build idea, future team, or P rank
alone never establishes ownership. Put only definite future acquisitions in planned.
Considering a pull is not a plan. For subject give the main target's name, or an empty string.
entities lists the explicitly mentioned character and Motive names. Copy the player's goal
verbatim if stated. Use empty lists and an empty goal for missing information. Return JSON."""


def route(query):
    q = query.lower()
    if re.search(r"\b(selector|free (?:\d.star )?(?:pick|choice)|selection ticket)\b", q):
        return "selector_choice"
    if re.search(r"\b(should i (?:get|pull|roll|summon|save)|worth (?:pulling|getting)|pity|pull for|haruskah)\b", q):
        return "pull_decision"
    if re.search(r"\b(motives?|myster(?:y|ies))\b", q):
        if re.search(r"\b(compare|versus|vs|difference|better|differ)\b", q):
            return "attunement_compare"
        if re.search(r"\b(best|pick|recommend\w*|equip|choose|use|fit\w*)\b", q):
            return "motive_choice"
    if re.search(r"\b(?:more|less|higher|lower|most|compare) (?:damage|dmg|dps)\b|\boutdamage\w*\b|\bdps comparison\b", q):
        return "damage_compare"
    if re.search(r"\b(teammates?|last slot|team comp\w*|build (?:a |two )?teams?|who (?:can|could|should) (?:support|boost|strengthen|buff|join|help))\b", q):
        return "team_build"
    return "lookup"


def request(query, graph):
    names = [d["name"] for _, d in graph.nodes(data=True) if d["kind"] == "char"]
    return json.dumps(dict(question=query, intent=route(query), characters=names), ensure_ascii=False)


def clean(text):
    text = re.sub(r"\b2\b", "ii", text.casefold())
    return " ".join(re.findall(r"\w+", text))


def catalog_names(graph, query):
    aliases = {}
    for _, d in graph.nodes(data=True):
        if d["kind"] not in ("char", "motive"):
            continue
        name = clean(d["name"])
        aliases[name] = d["id"]
        aliases[name.removesuffix(" ii").removeprefix("the ")] = d["id"]
    text = " " + clean(query) + " "
    direct = {v for k, v in aliases.items() if f" {k} " in text}
    def resolve(label):
        label = clean(re.sub(r"\bP[0-6]\b", "", label, flags=re.I))
        if not label:
            return None
        candidate = aliases.get(label)
        if not candidate:
            hits = get_close_matches(label, aliases, n=2, cutoff=0.86)
            if len({aliases[x] for x in hits}) == 1:
                candidate = aliases[hits[0]]
        if candidate in direct or (candidate and len(label) >= 4 and f" {label} " in text):
            return candidate
    return direct, resolve


def normalize(raw, query, graph):
    intent = route(query)
    direct, resolve = catalog_names(graph, query)

    def names(labels):
        return list(dict.fromkeys(x for label in labels if (x := resolve(label))))

    ids = list(dict.fromkeys(names(raw.entities + raw.owned + raw.planned + [raw.subject]) + sorted(direct)))
    chars = [x for x in ids if "char:" + x in graph]
    normalized = query
    for cid in chars:
        title = graph.nodes["char:" + cid]["name"]
        if title.endswith(" II"):
            normalized = re.sub(r"\b" + re.escape(title[:-3]) + r" 2\b", title, normalized, flags=re.I)
    for name in raw.entities + raw.owned + raw.planned + [raw.subject]:
        name = re.sub(r"\bP[0-6]\b", "", name, flags=re.I).strip()
        cid = resolve(name)
        if cid in chars and name.strip() and clean(name) != clean(graph.nodes["char:"+cid]["name"]):
            normalized = re.sub(r"\b" + re.escape(name) + r"\b", graph.nodes["char:"+cid]["name"], normalized, flags=re.I)
    ranks = progression(normalized, graph, ["char:" + x for x in chars])
    owned = {x: ranks.get(x) for x in names(raw.owned) if x in chars}
    roster = re.search(r"\bi (?:have|own|use)\s+([^.!?\n]+)", normalized, re.I)
    if roster:
        clause = re.split(r"\b(?:but|plan|want|intend|should|if|with my|as my)\b", roster[1], flags=re.I)[0]
        stated = [graph.nodes[n]["id"] for n in character_ids(graph, clause)]
        if stated:
            owned = {x: ranks.get(x) for x in stated}
    planned = [x for x in names(raw.planned) if x in chars and x not in owned]
    if not re.search(r"\b(i (have|own|got|use)|my (team|main|roster)|i'm using|i've got)\b",query,re.I):
        owned = {}
    if not re.search(r"\b(plan\w*|intend\w*|going to|will get|will pull)\b",query,re.I):
        planned = []
    goal = raw.goal.strip()
    if not goal or goal.casefold() not in query.casefold():
        goal = ""
    explicit_goal = re.search(r"\bmy goal is\s+([^.!?\n]+)", query, re.I)
    if explicit_goal:
        goal = explicit_goal[1]
    state = PlayerState(owned=owned, planned=planned, goal=goal,
                        assume_fully_built=not bool(re.search(r"\b(unbuilt|underbuilt|not fully built)\b",query,re.I)))
    focus = resolve(raw.subject) or (chars[0] if len(chars)==1 else "")
    if intent == "pull_decision" and not focus:
        candidates = [x for x in ids if x not in owned]
        if len(candidates) == 1:
            focus = candidates[0]
    if intent == "pull_decision" and any(x.startswith("motive-") for x in ids) and re.search(r"\b(motive|mystery)\b", query, re.I):
        focus = next(x for x in ids if x.startswith("motive-"))
    if intent == "selector_choice":
        subject = Subject(type="selector", name="Free Selector")
    elif intent == "pull_decision" and re.search(r"\b(motives?|mystery|monologue)\b", query, re.I) and not focus:
        subject = Subject(type="motive", name="")
    elif focus:
        subject = Subject(type="character" if focus in chars else "motive", name=focus)
    else:
        subject = Subject(type="topic", name="")
    unknowns = []
    if intent == "pull_decision":
        if not goal:
            unknowns.append("goal")
        if not any(d["kind"] == "banner" and d["name"].casefold().removesuffix(" banner") in query.casefold()
                   for _,d in graph.nodes(data=True)):
            unknowns.append("banner")
        if not re.search(r"\b(?:is guaranteed|guaranteed featured|not guaranteed|have a guarantee)\b",query,re.I) or re.search(r"don't know|unsure|unknown",query,re.I):
            unknowns.append("guarantee")
        distance = re.search(r"(\d+)\s*(?:pulls?\s*)?(?:left\s*)?until pity", query, re.I)
        balance = re.search(r"(\d+)\s+pulls?\s+(?:available|saved)|\b(?:have|saved) (\d+) pulls?\b(?! (?:until|left until))",query,re.I)
        if distance:
            state.distance_to_pity = int(distance[1])
        if balance:
            state.pulls_available = int(balance[1] or balance[2])
        else:
            unknowns.append("balance")
        if re.search(r"\d+\s+until",query,re.I) and not re.search(r"until pity",query,re.I):
            unknowns.append("counter meaning")
    if intent in ("team_build", "selector_choice") and "full roster" not in query.lower():
        unknowns.append("remaining roster")
    if intent in ("attunement_compare","motive_choice") and not attunements(query):
        unknowns.append("attunement")
    if intent == "damage_compare":
        if not re.search(r"\b(?:against|target|enemy)\b", query,re.I):
            unknowns.append("target")
        if not re.search(r"\b(?:rotation|window|seconds?)\b|\d+s\b",query,re.I):
            unknowns.append("damage window")
        unknowns.append("comparable damage measurements")
    return Plan(intent=intent, player_state=state, subject=subject, entities=ids, unknowns=unknowns)


def attunements(query):
    ranks = []
    for match in re.finditer(r"\b(?:attunements?\s*(?:level\s*)?|a)([1-5])\b"
                             r"(?:\s*(?:and|vs\.?|versus|or|/)\s*([1-5])\b)?", query, re.I):
        ranks.extend(int(x) for x in match.groups() if x)
    if re.search(r"\bmax(?:imum)? attunement\b", query, re.I):
        ranks.append(5)
    return list(dict.fromkeys(ranks))


def extraction_schema(graph, retry=False):
    schema = Extraction.model_json_schema()
    if retry:
        names = [d["name"] for _, d in graph.nodes(data=True) if d["kind"] == "char"]
        for field in ("owned", "planned", "entities"):
            schema["properties"][field]["items"]["enum"] = names
        schema["properties"]["subject"]["enum"] = ["", *names]
    return schema


def classify(client, graph, query):
    for attempt in range(2):
        try:
            result = client.complete(request(query, graph), extraction_schema(graph, attempt),
                                     system=SYSTEM + ("\nUse short names once each, omit repetitions." if attempt else ""),
                                     schema_name="intent", max_tokens=512)
            plan = normalize(Extraction.model_validate_json(result), query, graph)
            if attempt:
                plan.extraction_status = "retried"
            return plan
        except ValueError:
            if attempt:
                plan = normalize(Extraction(owned=[], planned=[], goal="", subject="", entities=[]), query, graph)
                plan.extraction_status = "fallback"
                return plan
