"""The model reads the request and fills the board, in two short forms after the menu.

1. For every character named in the message: do they own them, and in which team?
2. The few details that this kind of decision needs.

Python finds the names and numbers that stand in the message, so none is forgotten or made up. What they mean is the model's call.
"""
import re
from difflib import get_close_matches

from app.retrieval import progression

from .board import SIZE

NOT = "not said"
READ = """You read a Silver Palace player's message and fill in a short form. Never answer the message and never add advice.
Write only what the message says. If it doesn't say something, choose "not said". Later sentences can correct earlier ones."""
SAY = "THE PLAYER'S MESSAGE\n"
NEW = "the new ones"
KINDS = [NOT, "damage", "survival", "stun", "other"]
MEANS = ["until pity", "saved", "unclear", "something else"]


def names_in(message, facts):
    """Characters named in the message, in order. Cynthia is Cynthia II, and a small typo still counts."""
    found = {}
    words = [(m[0].lower(), m.start()) for m in re.finditer(r"[^\W\d_]+", message)]
    for name in facts.chars:
        short = name.lower().removesuffix(" ii")
        hit = re.search(rf"\b{re.escape(short)}\b(?! (?:mystery|motive))", message.lower())
        if hit:
            found[name] = hit.start()
        elif " " not in short and len(short) > 4 and short not in {w for w, _ in words}:
            near = next((at for w, at in words if len(w) > 4 and get_close_matches(w, [short], cutoff=0.85)), None)
            if near is not None:
                found[name] = near
    return sorted(found, key=found.get)


def numbers_in(message):
    return list(dict.fromkeys(re.findall(r"(?<![\w.])\d+(?![\w%*]|-star| star)", message)))


def find(label, known):
    """A Motive the player named, whatever the capitals, 'The' or 'Mystery'."""
    short = lambda s: " ".join(re.sub(r"\b(the|mystery|motive)\b|\W", " ", s.lower()).split())
    table = {short(k): k for k in known}
    hit = get_close_matches(short(label or ""), table, n=1, cutoff=0.8)
    return table[hit[0]] if hit else None


def one(*options):
    return {"type": "string", "enum": list(options)}


def shape(fields):
    return {"type": "object", "additionalProperties": False, "required": list(fields), "properties": fields}


def details(kind, people, numbers, motives=False):
    """The second form. It only has the fields that this decision needs."""
    text, count = {"type": "string", "maxLength": 100}, one("0", "1", "2", "3", "whole team")
    who = {"type": "array", "items": one(*people), "maxItems": len(people)} if people else {"type": "array", "items": one("nobody"), "maxItems": 0}
    goal = dict(goal_kind=one(*KINDS), goal=text)
    if kind == "team":
        return dict(new_in_main_team=count, new_in_second_team=count, only_characters_they_own=one("yes", NOT), **(dict(also_wants_motives_for={"type": "array", "items": one(*people, NEW), "maxItems": 8}) if motives else {}), **goal)
    if kind == "motive":
        return dict(motive_for=who, stars=one(NOT, "3", "4", "5"), motives_they_own=text, **goal)
    return dict(pull_kind=one("character", "Motive"), character=one("none", *people), motive_name=text, for_team=one("main team", "second team", NOT), featured_is_guaranteed=one("yes", "no", NOT),
                **{f"number_{n}": one(*MEANS) for n in numbers}, **goal)


HELP = dict(
    team="""new_in_main_team: how many characters to find for the main team. "The last slot", "a teammate" or "who can help X" is "1". "whole team" if they ask you to build or complete that team, also around one character.
new_in_second_team: the same for a second team, "0" if the message has none.
only_characters_they_own: "yes" only if they say the picks must come from characters they have. Listing a team is not that.
also_wants_motives_for: who should get a Motive (Mystery) picked too. "the new ones" for the characters you will add.""",
    motive="""motive_for: the characters who need a Motive picked. stars: the rarity they ask for. motives_they_own: Motives they say they have, or "not said".""",
    pull="""pull_kind: whether the one they may pull for is a character or a Motive (Mystery). character: that character, or "none". motive_name: that Motive, or "not said".
for_team: the team the new one is meant for. If they want a second team, that is "second team".
featured_is_guaranteed: whether the player knows that the featured one is guaranteed. "I don't know" is "not said".
number_...: what this number in the message means. "until pity" if they are that far away from pity or a guarantee. "saved" if they have that many pulls. "unclear" if the message never says which of the two it is.""")
GOAL = """
goal_kind: "damage" if they want to hit harder, "survival" if they want to live longer, "stun" if they want to break enemies faster, "not said" only if the message has no goal at all.
goal: that goal in their own words, or "not said"."""


def fill(ask, message, facts, kind, motives=False):
    say, people = SAY + message, names_in(message, facts)
    who = {}
    if people:
        row = shape(dict(owns=one("yes", "no", "plans to get them", "thinking about getting them", NOT), team=one("main team", "second team", "no team")))
        who = ask("who is who", READ + """
Fill in a row for each character.
owns: "yes" if they have or use the character, or if the character is in their team. "no" only if they say they don't have them. "plans to get them" if they say they will get them.
team: "main team" for the team they have, play or are asking about. "second team" only for the characters that another team is built around or already has. "no team" for characters they own besides their teams, and for someone they may pull for.
If they want two teams, each around one character, the first is "main team" and the other "second team".""", say, shape({n: row for n in people}))
    numbers = numbers_in(message) if kind == "pull" else []
    rest = ask("details", READ + "\n" + HELP[kind] + GOAL, say + "\n\nTHEIR CHARACTERS\n" + ("\n".join(f"- {n}: owned {r['owns']}, {r['team']}" for n, r in who.items()) or "none named"), shape(details(kind, people, numbers, motives)))
    return board(kind, who, rest, facts, message)


def board(kind, who, rest, facts, message=""):
    """The forms as one board. The P ranks come from progression(), which the original route uses too."""
    ranks = progression(message, facts.graph, [facts.chars[n] for n in who])
    level = lambda n: ranks.get(facts.get(n)["id"])
    status = {"yes": "has", "plans to get them": "plans to get", "thinking about getting them": "thinking about"}
    want = None if kind != "pull" else rest["character"] if rest["pull_kind"] == "character" and rest["character"] != "none" else find(rest["motive_name"], facts.motives)
    lacks = [n for n, r in who.items() if r["owns"] == "no" and n != want]
    place = {n: "second team" if n == want and rest["for_team"] == "second team" else r["team"] for n, r in who.items()}
    if kind in ("team", "motive") and "main team" not in place.values():
        place = {n: "main team" if p == "no team" and n not in lacks else p for n, p in place.items()}
    teams = []
    for title in ("main", "second"):
        slots = [dict(character=n, rank=level(n), motive=None, status="thinking about" if n == want and who[n]["owns"] != "yes" else status.get(who[n]["owns"], "has"))
                 for n, p in place.items() if p == title + " team" and n not in lacks and not (n == want and who[n]["owns"] != "yes" and rest["for_team"] == NOT)][:SIZE]
        teams.append(dict(name=title, slots=slots, add=min({"whole team": SIZE}.get(more := rest.get(f"new_in_{title}_team", "0")) or int(more), SIZE - len(slots))))
    if not teams[1]["slots"] and not teams[1]["add"] and rest.get("for_team") != "second team":
        teams.pop()
    on = {s["character"] for t in teams for s in t["slots"]}
    means = {n: rest.get(f"number_{n}", "") for n in numbers_in(message)}
    pick = lambda start: next((int(n) for n, m in means.items() if m == start), None)
    goal = rest.get("goal", NOT).strip()
    return dict(teams=teams, bench=[dict(character=n, rank=level(n)) for n, r in who.items() if n not in on and r["owns"] == "yes"],
                lacks=lacks, only_owned=rest.get("only_characters_they_own") == "yes",
                motive_for=[n for n in dict.fromkeys(rest.get("motive_for") or rest.get("also_wants_motives_for") or []) if n in on or n == NEW], motive_stars=int(rest["stars"]) if rest.get("stars", NOT) != NOT else None,
                motives_owned=[m for m in (find(x, facts.motives) for x in re.split(r",| and ", rest.get("motives_they_own", ""))) if m], pull_for=want,
                goal="" if goal.lower().strip(".") in ("", NOT, "none") else goal, goal_kind=None if rest.get("goal_kind", NOT) == NOT else rest["goal_kind"],
                pulls_until_pity=pick("until pity"), pulls_owned=pick("saved"), unclear=pick("unclear"),
                guaranteed=None if rest.get("featured_is_guaranteed", NOT) == NOT else rest["featured_is_guaranteed"])
