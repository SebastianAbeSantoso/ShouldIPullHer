import re
from collections import defaultdict

from .evidence import SENTENCE_BREAK

ELEMENTS = "alba ferrugo fulmen glacies gravitas ignis radiatio"
VERSION = "damage-v2"
DAMAGE = r"(?:dmg|damage)\b"
TEAM = r"\b(?:team(?:mates?)?|allies|party|all characters)\b"


def patterns(attributes):
    names = set(ELEMENTS.split()) | {a.strip().lower() for a in attributes if a.strip()}
    element = "|".join(map(re.escape, sorted(names, key=lambda x: (-len(x), x))))
    attack = re.compile(
        rf"\b(?:deal(?:s|ing)?|inflicts?|causes?|takes?)\s+"
        rf"(?:(?:an?|additional|instances?|of|aoe|\d+(?:\.\d+)?%?)\s+){{0,8}}"
        rf"({element})\s+(?:resonance\s+)?{DAMAGE}(?!\s+(?:dealt|bonus|taken|is increased))", re.I)
    bonus = re.compile(
        rf"\b(?:({element}|\w+) )?{DAMAGE} (?:dealt by|of|for|is amplified for) all (?:other )?characters in the team\b"
        rf"|\ball characters in the team deal [\d./]+% more ({element}) {DAMAGE}", re.I)
    return names, attack, bonus


DEFAULT = patterns([])


def candidate(sentence):
    return bool(re.search(TEAM, sentence, re.I) and re.search(r"\b" + DAMAGE, sentence, re.I))


def team_elements(sentence, rules=DEFAULT):
    names, _, bonus = rules
    if not re.search(r"\b(?:increas\w*|amplif\w*|more|boost\w*)\b", sentence, re.I):
        return
    for match in bonus.finditer(sentence.lower()):
        word = match[1] or match[2]
        if word in names:
            yield word
        elif word in {None, "the", "their", "amplifies", "amplify", "increases", "increase", "boosts"}:
            yield "general"


def analyze(text, rules=DEFAULT):
    _, attack, _ = rules
    edges = defaultdict(list)
    audit = []
    start = 0
    for sentence in SENTENCE_BREAK.split(text):
        start = text.index(sentence, start)
        end = start + len(sentence)
        for hit in attack.finditer(sentence):
            edges["DEALS", hit[1].lower()].append((start, end))
        if candidate(sentence):
            elements = set(team_elements(sentence, rules))
            for element in sorted(elements):
                edges["BOOSTS_TEAM", element].append((start, end))
            if not elements:
                audit.append(dict(start=start, end=end, text=sentence, status="unmatched_team_damage"))
        start = end
    return edges, audit


def tags(text):
    edges, _ = analyze(text)
    return {rel.lower(): sorted(e for r, e in edges if r == rel) for rel in ("DEALS", "BOOSTS_TEAM")}
