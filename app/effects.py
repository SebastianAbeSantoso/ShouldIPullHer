import re
from dataclasses import dataclass

NUMBER = r"\d+(?:\.\d+)?"
VALUE = rf"{NUMBER}(?:/{NUMBER})*"
ELEMENT = r"(?:Ignis|Gravitas|Glacies|Radiatio|Fulmen|Alba|Ferrugo)"
STAT = (
    rf"(?:{ELEMENT}|Skill|CRIT|Break|Ultimate|Basic Attack|Charged Attack) DMG|"
    r"Ultimate Charge Efficiency|Resonance RES Penetration|Resonance Efficiency|"
    r"Resonance CRIT Multiplier|Resonance CRIT|CRIT Rate|ATK|Max HP|HP|DEF"
)
TEAM = r"(?:dealt by|for|of) all characters in the team"
DURATION = rf"(?: for (?:the next )?(?P<seconds>{NUMBER})s)?"
DAMAGE = re.compile(
    rf"\b(?:deal(?:s|ing)? (?:an instance of )?(?:AoE )?|all enemies take )"
    rf"(?P<element>{ELEMENT}) DMG\b", re.I,
)
TEAM_BONUS = re.compile(
    rf"(?P<stat>{STAT}|DMG) {TEAM} (?:is increased |is amplified |increases )?by "
    rf"(?P<value>{VALUE})%{DURATION}", re.I,
)
SELF_BONUS = re.compile(
    rf"(?:increas(?:ing|es) (?:\w+'s )?(?P<active>{STAT})|(?P<passive>{STAT}) is increased)"
    rf" by (?P<value>{VALUE})%{DURATION}", re.I,
)
GAIN = re.compile(
    rf"(?:gains?|deals?|and) (?P<value>{VALUE})% (?:(?:more|increased) )?"
    rf"(?P<stat>{STAT})\b{DURATION}", re.I,
)
STACK = re.compile(r"(?:stacks|stacking) up to (\d+) times", re.I)
STATE = re.compile(r"\b([A-Z][a-z]+(?: [A-Z][a-z]+)*) State\b")


@dataclass(frozen=True)
class Fact:
    relation: str
    concept: str
    target: str
    value: str | None = None
    seconds: float | None = None
    interval: float | None = None
    cooldown: float | None = None


def concept(name):
    name = name.lower()
    if re.fullmatch(ELEMENT + " DMG", name, re.I):
        return "damage:" + name.split()[0]
    return "stat:" + name.replace(" ", "-")


def bonus(match, stat, target):
    duration = match["seconds"]
    return Fact("BOOSTS", concept(stat), target, match["value"] + "%",
                float(duration) if duration else None)


def facts(sentence, owner, equipment=False, named_target=None):
    lower = sentence.lower()
    for hit in DAMAGE.finditer(sentence):
        all_enemies = "all enemies take" in lower or "to all enemies" in lower
        interval = 1.0 if sentence[hit.end():].startswith(" once per second") else None
        yield Fact("DEALS", "damage:" + hit["element"].lower(),
                   "all_enemies" if all_enemies else "enemy", interval=interval)

    for hit in TEAM_BONUS.finditer(sentence):
        yield bonus(hit, hit["stat"], "team")
    if "team" not in lower or lower.endswith("for all characters in the team."):
        for hit in SELF_BONUS.finditer(sentence):
            if "enemy's" in lower or "target's" in lower:
                continue
            target = "team" if "team" in lower else named_target or "self"
            yield bonus(hit, hit["active"] or hit["passive"], target)
    for hit in GAIN.finditer(sentence):
        prefix = lower[:hit.start()]
        if "all characters in the team" in prefix:
            yield bonus(hit, hit["stat"], "team")
        elif equipment and "team" not in prefix:
            yield bonus(hit, hit["stat"], "self")

    if re.search(r"granting (?:a shield to all characters in the team|all characters in the team a shield)", sentence):
        duration = re.search(r"shield .*? for (\d+)s", sentence)
        yield Fact("GRANTS", "utility:shield", "team", seconds=float(duration[1]) if duration else None)
    if "heal all characters in the team" in sentence:
        healing = re.search(r"heal all characters in the team 1 time every second for (\d+)s", sentence)
        yield Fact("GRANTS", "utility:healing", "team",
                   seconds=float(healing[1]) if healing else None, interval=1 if healing else None)

    if "recovers the Rage expended" in sentence:
        delay = re.search(r"1 times every (\d+)s", sentence)
        yield Fact("REFUNDS", "resource:rage", "self", cooldown=float(delay[1]) if delay else None)

    action = re.match(r"(.+?) While in .+? State, press \w+ to ", sentence)
    if action and ":" not in action[1]:
        yield Fact("TRIGGERS", f"action:{owner}:" + action[1].lower().replace(" ", "-"), "self")

    for hit in STATE.finditer(sentence):
        state = f"state:{owner}:" + hit[1].lower().replace(" ", "-")
        before, after = sentence[:hit.start()].lower(), sentence[hit.end():]
        if re.search(r"\benter (?:the )?$", before):
            duration = re.match(r" for (\d+)s", after)
            yield Fact("STARTS", state, "self", seconds=float(duration[1]) if duration else None)
        elif after.startswith(" ends after"):
            yield Fact("ENDS", state, "self")
        elif re.search(r"(?:while|when) in (?:the )?$", before) and not re.search(r"cannot|isn't", before):
            yield Fact("REQUIRES", state, "self")


def clauses(body):
    boundary = r"(?<=[.!?])\s+|(?<=,)\s+(?=and when )"
    starts = [0, *(m.end() for m in re.finditer(boundary, body)), len(body)]
    for i, (start, end) in enumerate(zip(starts, starts[1:])):
        sentence = body[start:end].rstrip()
        if sentence.startswith(("Effect stacks up to", "This effect can trigger up to")) and i:
            continue
        if body[end:].startswith(("Effect stacks up to", "This effect can trigger up to")):
            end = starts[i + 2]
        sentence = body[start:end].rstrip()
        yield start, start + len(sentence), sentence


def trigger(sentence):
    match = re.search(r"\b((?:When|After|Upon|While|Each time|Whenever|If)\b[^,]+),", sentence)
    if match:
        return match[1]
    match = re.search(r"\bwhen ([^.,]+)", sentence, re.I)
    if match:
        return match[0]
    match = re.match(r"((?:Using|Hitting|Entering|Skill use)\b.*?) (?:increases|amplifies|grants) ", sentence)
    return match[1] if match else None
