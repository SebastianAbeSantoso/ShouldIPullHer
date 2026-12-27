"""Four ways to find passages, cheapest first: plain RAG, plain GraphRAG, a route that a tiny MoE picks, and one call to Qwen.

Python lists the routes from the links that exist around the starting points, at most two links long, and FAISS shortlists five.
The model sees them as numbered lines and replies with one number. Python walks the route and FAISS ranks what it reaches.
"""
from collections import defaultdict
from itertools import zip_longest

from app.graph import neighbors

from .walker import Walker

SHORT, WIDE, PICKS = 5, 20, 3

TO_HUB = {"HAS_ELEMENT": "{start}'s element is {hub}", "DEALS": "{start} deals {hub} damage", "HAS_CLASS": "{start}'s class is {hub}", "HAS_RARITY": "{start} is {hub}-star"}
FROM_HUB = {
    ("HAS_ELEMENT", "char"): "{the} {hub} characters and what they do",
    ("HAS_CLASS", "char"): "{the} {hub} characters and what they do",
    ("HAS_CLASS", "motive"): "the Motives that {hub} characters can use",
    ("HAS_RARITY", "char"): "{the} {hub}-star characters and what they do",
    ("HAS_RARITY", "motive"): "the {hub}-star Motives",
    ("BOOSTS_TEAM", "motive"): "the Motives that raise the whole team's {hub} damage",
    ("HAS_RESONANCE", "resonance"): "what {hub} Resonance does when it is full",
    ("GOVERNED_BY", "rule"): "the game rule for {hub}",
}
HELP = {"damage": "what others do that raises {what} damage, for the team or against enemies", "safety": "who else heals or shields the team", "charge": "who else speeds up the team's Ultimates"}
OWN = {("SIGNATURE", "char"): "the Motive made for {start}", ("SIGNATURE", "motive"): "the character {start} was made for", "SUGGESTS_CATALYST": "the Catalysts suggested for {start}", "SUGGESTS_IMPLEMENT": "the Implements suggested for {start}", "SUGGESTS_EPIPHANY": "the Epiphanies suggested for {start}",
       "ELIGIBLE_CHARACTER": "the free selector that offers {start}", "ELIGIBLE_MOTIVE": "the free selector that offers {start}", "GOVERNED_BY": "the game rules behind {start}'s role"}


class Finder(Walker):
    """Everything about one question. The question is embedded once, and each route text once per index."""

    def parts(self, node):
        """A character's own passages: the page, the skills and the upgrades."""
        ids = list(self.index.parents[self.graph.nodes[node]["id"]].child_ids)
        for relation in ("HAS_SKILL", "HAS_PSYCHE"):
            ids += [i for _, _, _, proof in neighbors(self.graph, node, relation) for i in proof]
        return ids

    def name(self, node):
        name = self.graph.nodes[node]["name"]
        return name.title() if self.graph.nodes[node]["kind"] == "element" else name

    def text_of(self, node):
        if self.graph.nodes[node]["kind"] == "char":
            return self.parts(node)
        record = self.index.parents.get(self.graph.nodes[node].get("id"))
        return list(record.child_ids) if record else []

    def routes(self):
        """{text: evidence ids} for every route that leads somewhere."""
        out = defaultdict(list)
        for start in self.named or self.starts:
            data = self.graph.nodes[start]
            if data["kind"] in ("element", "class", "resonance"):
                self.from_hub(out, start, start, "")
                continue
            if data["kind"] not in ("char", "motive"):
                continue
            hubs = {}
            for node in [start, *(n for r in ("HAS_SKILL",) for _, _, n, _ in neighbors(self.graph, start, r))]:
                for relation, words in TO_HUB.items():
                    for _, _, hub, _ in neighbors(self.graph, node, relation):
                        hubs.setdefault(hub, words.format(start=data["name"], hub=self.name(hub)) + ": ")
            for hub, words in hubs.items():
                self.from_hub(out, start, hub, words)
            for first in ("HAS_BUILD", "HAS_ROLE", None):
                middles = [start] if first is None else [n for _, _, n, _ in neighbors(self.graph, start, first)]
                for middle in middles:
                    for incoming in (False, True):
                        for src, relation, dst, _ in neighbors(self.graph, middle, incoming=incoming):
                            words = OWN.get(relation) or OWN.get((relation, data["kind"]))
                            if words and (relation != "GOVERNED_BY" or first == "HAS_ROLE"):
                                out[words.format(start=data["name"])] += self.text_of(src if incoming else dst)
            if data["kind"] == "char":
                for other in self.facts.chars:
                    for line in self.facts.lines(other, 6, [data["name"]]) if other != data["name"] else ():
                        what = line["element"] or "everyone's"
                        out[f"{data['name']}: " + HELP[line["kind"]].format(what=what)] += line["ids"]
        return {text: list(dict.fromkeys(ids)) for text, ids in out.items() if ids}

    def from_hub(self, out, start, hub, words):
        name = self.name(hub)
        for incoming in (False, True):
            for src, relation, dst, _ in neighbors(self.graph, hub, incoming=incoming):
                other = src if incoming else dst
                line = FROM_HUB.get((relation, self.graph.nodes[other]["kind"]))
                if line and other != start:
                    same = self.graph.nodes[other]["kind"] == self.graph.nodes[start]["kind"]
                    out[words + line.format(hub=name, the="the other" if same else "the")] += self.text_of(other)

    def near(self):
        """The routes, closest to the question first."""
        self.found = self.routes()
        cache = self.index.__dict__.setdefault("route_vectors", {})
        new = [t for t in self.found if t not in cache]
        if new:
            cache.update(zip(new, self.encoder.encode(new)))
        question = self.encoder.encode([self.query])[0]
        return sorted(self.found, key=lambda t: -float(question @ cache[t]))

    def cost(self, ids):
        return self.count("\n\n".join(f"[{i}] {self.index.evidence[i].title}\n{self.index.evidence[i].text}" for i in ids))

    def take(self, routes, cut=True):
        """The start, then what these routes reach, closest to the question first, up to the same token budget."""
        held, scores = [e.id for e in self.select()], {}
        for text in routes:
            for value, item in self.index.search(self.encoder, f"{self.query} {text}", len(self.index.evidence)):
                scores[item.id] = max(float(value), scores.get(item.id, -1))
        reached = sorted({i for t in routes for i in self.found[t]} - set(held), key=lambda i: (-scores.get(i, -1), i))
        ids = self.fill(held, reached) if cut else [*held, *reached]
        return ids, len(ids) > len(held)

    def fill(self, held, ids):
        held, total = list(held), self.cost(held)
        for i in ids:
            extra = self.cost([i]) + 2
            if i not in held and total + extra <= self.budget:
                held.append(i)
                total += extra
        self.tokens = total
        return held


CHOOSE = """You choose where to look for the answer to a Silver Palace player's question. Silver Palace is a gacha game. Never answer the question, only reply with a number."""
PICK = {}
PICK["plain"] = """PASSAGES
{passages}

QUESTION
{question}

Where is the answer? Take the first number that fits, because every step further costs time.
1 = in the PASSAGES, which already say what the question asks for
2 = with {names}: in a skill, upgrade or detail of {names} that the PASSAGES don't show
{routes}
{last} = none of these"""
PICK["examples"] = """Three examples with made-up names.
QUESTION: How long does Mira's shield last? PASSAGES: Mira's Skill gives a shield for 20s. Then 1, because the PASSAGES say how long.
QUESTION: What does Mira's Ultimate do? PASSAGES: only Mira's Skill and her page. Then 2, because it is about Mira herself and the PASSAGES don't show it.
QUESTION: Who can raise the damage type that Mira deals? PASSAGES: only Mira. Then the number of the line about others who raise that damage, because the answer is someone else.

""" + PICK["plain"]
PICK["steps"] = """PASSAGES
{passages}

QUESTION
{question}

Decide like this. If the question asks for something that the PASSAGES already say, reply 1. If it asks about {names} and nobody else, reply 2. If it asks for someone or something other than {names}, reply with the line below that leads there.
1 = the PASSAGES say it
2 = more about {names}
{routes}
{last} = none of these"""
FORM = "examples"
WALK = """You choose where to look for the answer to a Silver Palace player's question. Silver Palace is a gacha game. Never answer the question.
Reply with the numbers of the lines most likely to lead to the answer, three at most, best first. Reply with an empty list if none of them helps."""


def reads(finder, question, texts):
    evidence = finder.index.evidence
    return "PASSAGES\n" + "\n".join(f"- {evidence[i].title}: {evidence[i].text}" for i in texts) + f"\n\nQUESTION\n{question}"


def request(finder, start, short, form=None):
    """What the MoE reads: the closest passages, the question and the numbered choices."""
    evidence, names = finder.index.evidence, " and ".join(finder.name(n) for n in finder.named) or "what the question names"
    return PICK[form or FORM].format(passages="\n".join(f"- {evidence[i].title}: {evidence[i].text}" for i in start), question=finder.query, names=names,
                                     routes="\n".join(f"{n} = {t}" for n, t in enumerate(short, 3)), last=len(short) + 3)


def find(ask_moe, ask_qwen, finder):
    """The passages for this question, with a log. Each ask is one short call: ask(system, user, schema) -> dict."""
    question = finder.query
    start = [e.id for e in finder.select()]
    ranked = finder.near()
    short = ranked[:SHORT]
    last = len(short) + 3
    schema = {"type": "object", "additionalProperties": False, "required": ["number"], "properties": {"number": {"type": "integer", "enum": list(range(1, last + 1))}}}
    number = ask_moe(CHOOSE, request(finder, start, short), schema)["number"]
    log = dict(number=number, short=short, routes=len(ranked), start=start)
    if number == 1:
        finder.tokens = finder.cost(start)
        return start, dict(log, mode="RAG biasa")
    if number == 2:
        ids = [i for x in finder.find(several=False).values() for i in x]
        finder.tokens = finder.used_tokens
        return ids, dict(log, mode="GraphRAG biasa")
    if number < last:
        route = short[number - 3]
        ids, more = finder.take([route])
        if more:
            return ids, dict(log, mode="Penelusur MoE", route=route)
    wide = ranked[:WIDE]
    schema = {"type": "object", "additionalProperties": False, "required": ["numbers"],
              "properties": {"numbers": {"type": "array", "maxItems": PICKS, "items": {"type": "integer", "enum": list(range(1, len(wide) + 1))}}}}
    user = reads(finder, question, start) + "\n\nLINES\n" + "\n".join(f"{n} = {t}" for n, t in enumerate(wide, 1))
    picked = [wide[n - 1] for n in dict.fromkeys(ask_qwen(WALK, user, schema)["numbers"])] if wide else []
    ids, _ = finder.take(picked)
    return ids, dict(log, mode="Penelusur Qwen", picked=picked)


ROUTES = 5
GRAPHRAG = "GraphRAG biasa"
CHECK_HEAD = """You help find the information for a Silver Palace player's question. Silver Palace is a gacha game. Never answer the question yourself.
PASSAGES are what was found so far. LINES are places that were not looked at yet.
"""
CHECK = {
    "enough": CHECK_HEAD + """Are these PASSAGES enough to answer the question? If they are, reply with an empty list. If they are not, reply with the numbers of the LINES most likely to hold what is missing, three at most, best first.""",
    "help": CHECK_HEAD + """Will any additional information help to answer the question? If not, reply with an empty list. If it will, reply with the numbers of the LINES that would help, three at most, best first.""",
    "gap": CHECK_HEAD + """First write in "missing" what the question asks for that the PASSAGES don't say, in ten words at most, or "nothing" if they say it all. Then reply with the numbers of the LINES most likely to hold that missing piece, three at most, best first, or an empty list if nothing is missing.""",
}


def pool(finder, ranked, routes=ROUTES, plain=False):
    """The routes to walk. plain adds what the plain GraphRAG walk reaches, as one more route."""
    chosen = list(ranked[:routes])
    if plain:
        finder.found[GRAPHRAG] = [i for x in finder.find(several=False).values() for i in x]
        chosen.append(GRAPHRAG)
    return chosen


def more_routes(ask, finder, ids, rest, form):
    """One look by Qwen at what was found: nothing more, or up to three of the routes not walked yet."""
    if not rest:
        return [], {}
    numbers = {"type": "array", "maxItems": PICKS, "items": {"type": "integer", "enum": list(range(1, len(rest) + 1))}}
    fields = {"missing": {"type": "string", "maxLength": 120}, "numbers": numbers} if form == "gap" else {"numbers": numbers}
    schema = {"type": "object", "additionalProperties": False, "required": list(fields), "properties": fields}
    reply = ask(CHECK[form], reads(finder, finder.query, ids) + "\n\nLINES\n" + "\n".join(f"{n} = {t}" for n, t in enumerate(rest, 1)), schema)
    if reply.get("missing", "").strip(" .\"").lower() == "nothing":
        return [], reply
    return [rest[n - 1] for n in dict.fromkeys(reply["numbers"])], reply


def widen(finder, chosen, more):
    """The first routes and the ones Qwen asked for take turns, so that neither uses up the budget alone."""
    begun = [e.id for e in finder.select()]
    first, second = ([i for i in finder.take(part, cut=False)[0] if i not in begun] for part in (chosen, more))
    turns = [i for pair in zip_longest(second, first) for i in pair if i]
    return finder.fill(begun, turns)


def grouped(finder, ids):
    """For the writer: the passages of one character or item together, in the order in which their owners came up."""
    owners = defaultdict(list)
    for i in ids:
        owners[finder.owner(finder.nodes[finder.index.evidence[i].record_id])].append(i)
    return [i for part in owners.values() for i in part]
