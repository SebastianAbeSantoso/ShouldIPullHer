import re
from functools import lru_cache

from .evidence import SENTENCE_BREAK

ELEMENTS = "alba ferrugo fulmen glacies gravitas ignis radiatio"
VOCABULARY = {
    "damage": ("DEALS BOOSTS", ELEMENTS),
    "stat": ("BOOSTS REDUCES", """
        atk def crit-rate crit-dmg max-hp healing-bonus shield-strength charge-rate break-exploit
        resonance-efficiency resonance-res-penetration resonance-crit resonance-crit-multiplier
        ultimate-charge-efficiency ultimate-duration alba-res ferrugo-res fulmen-res glacies-res
        gravitas-res ignis-res radiatio-res basic-attack-dmg charged-attack-dmg charged-dmg
        break-dmg skill-dmg hold-skill-dmg ultimate-dmg tactical-assault-dmg flowing-shield-dmg
        skill-final-dmg ultimate-final-dmg charged-attack-final-dmg tactical-assault-final-dmg
        artless-strike-final-dmg faulty-part-removal-final-dmg stress-relief-final-dmg
        brimming-champagne-final-dmg crimson-bloom-final-dmg triple-steel-shot-final-dmg
        charged-attack-detonation-final-dmg final-dmg-of-all-to-ashes final-dmg-of-strategic-retreat
        final-dmg-of-rose-blooms final-dmg-of-the-enhanced-charged-attack
    """),
    "resource": ("GAINS SPENDS REFUNDS", """
        ammunition blazing-ash break-exploit camera-battery chainsaw-speed champagne-bubbles
        combat-instinct energy first-hand-intel fluffiness funds gravity-overdrive intellectual-zeal
        joint-delivery languor liquid-assets maximum-current multi-line-delivery muscle-memory
        overheat pressure rage reactor-energy research-findings reserve-ammo rose-petals
        short-dart single-delivery snooze special-ammo special-serum stalwart-fury stamina
        street-smarts sweetness thoughts triple-steel-shot ultimate-charge ultimate-energy
        vengeful-flame volt-charge working-hypothesis
    """),
    "state": ("STARTS REQUIRES ENDS", """
        bright-rhythm buzzed concentration envenom fluffiness fluffy gravity-overdrive
        hopeless-love inebriation innocence joint-reporting marked overheat piercing-gaze
        quenched relentless-tail serum-effect shooting slacking-off soulless-and-heartless
        sweetness-overload time-dilation tipsy torment truth-undenied zeroth-shell artillery-form
    """),
    "action": ("TRIGGERS PREVENTS", """
        all-to-ashes basic-attack charged-attack hold-skill ultimate tactical-assault clash
        crimson-bloom dodge-counter headbutt ivory-missive parry-counter ruthless-law
        skill special-delivery stress-relief troubles-away pursuit-attack charged-shot
    """),
}

# A concept may match several spellings, but only one graph identifier.
SPECIAL = {
    "utility:damage": ("BLOCKS", r"\b(?:blocks?|negates?|negated|immune to)\b[^.!?]{0,55}\b(?:dmg|damage|attacks?)\b|\b(?:dmg|damage) (?:is )?negated\b"),
    "utility:shield": ("GRANTS", r"\b(?:grants?|granting|gains?|creates?|provides?|generates?|receives?)\b[^.!?]{0,60}\bshield\b"),
    "utility:healing": ("GRANTS", r"\bheal(?:s|ing|ed)?\b|\brestores?\b[^.!?]{0,45}\bhp\b"),
    "utility:pull": ("TRIGGERS", r"\bpulls?\b|\bgathers? (?:the )?enem"),
    "utility:gravity-field": ("TRIGGERS", r"\bcreates? (?:a )?gravity field\b"),
    "utility:rose-bloom": ("TRIGGERS", r"\b(?:spawns?|leaves?|creates?) (?:\d+ )?rose blooms?\b|\brose blooms? sprout\b"),
    "stat:final-dmg": ("BOOSTS", r"\bfinal dmg by\b"),
    "stat:final-dmg-taken": ("BOOSTS", r"\btake [\d./]+% increased final dmg\b"),
    "stat:def-ignore": ("BOOSTS", r"\bignores? [\d./]+% of (?:the )?(?:enemy|target) def\b"),
    "stat:relentless-tail-effect": ("BOOSTS", r"\beffect of relentless tail\b"),
    "stat:joint-reporting-effect": ("BOOSTS", r"\beffect of joint reporting\b"),
    "stat:signature-move-final-dmg": ("BOOSTS", r"\bfinal dmg of [^.]*charged attack: signature move\b"),
    "stat:hold-skill-extra-hit": ("TRIGGERS", r"\badditional [\d./]+% of the hold skill damage\b"),
    "resource:chainsaw-speed-decay": ("PREVENTS", r"\bchainsaw speed no longer decreases\b"),
    "stat:dmg-taken": ("BOOSTS REDUCES", r"\bincoming (?:dmg|damage)\b|\bdmg taken\b|\btakes? [\d./]+% (?:less|more|increased) dmg\b"),
    "stat:dmg-dealt": ("BOOSTS", r"\b(?:their|character|her|his) dmg (?:is increased|by|dealt to)|\b(?:amplif(?:y|ies)|increases?) dmg (?:by|for|dealt by)|\b(?:ultimate|skill|used|assault), dmg (?:dealt by|is amplified|for all|of all)|\b(?:they|and) deals? [\d./]+% (?:more|increased) dmg\b"),
}

ALIASES = {
    "stat:def": r"(?<!enemy )(?<!target )(?<!own )def(?! ignore)",
    "stat:hold-skill-dmg": r"hold skill dmg|dmg dealt with the next \d+ hold skill attacks",
    "stat:tactical-assault-dmg": r"tactical assault dmg|tactical assault hits [^.]*deal [\d./]+% more dmg",
    "stat:ultimate-final-dmg": r"ultimate final dmg|final dmg of (?:the next |[\w]+ )?ultimate",
    "state:marked": r"marked|marks? them|expends the mark",
    "resource:camera-battery": r"camera batter(?:y|ies)",
    "resource:short-dart": r"short darts?",
    "stat:basic-attack-dmg": r"basic attack dmg|basic attacks? deal [\d./]+% more dmg",
    "stat:ultimate-dmg": r"ultimate dmg|(?<!final )dmg of (?:her |his |the )?next ultimate",
    "stat:skill-dmg": r"(?<!hold )skill dmg",
    "stat:resonance-crit": r"resonance crit(?! multiplier)",
    "action:charged-attack": r"charged attacks?",
    "action:basic-attack": r"basic attacks?",
    "resource:energy": r"(?<!ultimate )(?<!reactor )energy",
}


def compile_catalog():
    for kind, (relations, names) in VOCABULARY.items():
        for name in names.split():
            concept = f"{kind}:{name}"
            phrase = ALIASES.get(concept, name.replace("-", " "))
            yield concept, relations.split(), re.compile(rf"\b(?:{phrase})\b", re.I)
    for concept, (relations, pattern) in SPECIAL.items():
        yield concept, relations.split(), re.compile(pattern, re.I)


CATALOG = tuple(compile_catalog())


def line_choices(line):
    outcome = re.sub(r"^(?:when|while|if|after|upon)\b[^,]*,\s*", "", line, flags=re.I)
    if re.search(r"\bincreases? the dmg for all\b", line, re.I):
        yield "BOOSTS stat:dmg-dealt"
    if re.search(r"\btake an additional [\d./]+% dmg\b", line, re.I):
        yield "BOOSTS stat:dmg-taken"
    for concept, relations, pattern in CATALOG:
        if not pattern.search(line):
            continue
        if (concept.startswith("action:") and not pattern.search(outcome)
                and not outcome.lower().startswith("it triggers")):
            continue
        if concept.startswith("resource:"):
            if concept == "resource:chainsaw-speed" and "no longer decreases" in line.lower():
                continue
            name = pattern.pattern
            if re.search(rf"\b(?:recovers?|refunds?) (?:the |all )?{name} (?:spent|expended)\b", outcome, re.I):
                relations = ("REFUNDS",)
        for relation in relations:
            yield f"{relation} {concept}"


@lru_cache(maxsize=2048)
def choices(text):
    text = re.sub(r"[-\s]+", " ", text.replace("'s ", " ").replace("’s ", " "))
    return tuple(dict.fromkeys(option for line in SENTENCE_BREAK.split(text)
                               for option in line_choices(line)))


def legacy_choice(relation, concept, text):
    """Map old labels only when the cited evidence supports a specific replacement."""
    allowed = choices(text)
    if f"{relation} {concept}" in allowed:
        return relation, concept
    kind, name = concept.split(":", 1)
    if kind == "stat" and relation == "REDUCES" and name in ELEMENTS.split():
        return relation, f"stat:{name}-res"
    if kind == "stat" and relation == "BOOSTS" and f"GAINS resource:{name}" in allowed:
        phrase = name.replace("-", " ")
        if re.search(rf"\b(?:grants?|builds?|gain(?:s|ing)?) [\d/]+ {phrase}\b",
                     text.replace("-", " "), re.I):
            return "GAINS", "resource:" + name
    if kind == "damage" and name in {"all", "any", "incoming", "taken", "dmg"}:
        if relation == "BLOCKS":
            return relation, "utility:damage"
        matches = [c for c in ("stat:dmg-taken", "stat:dmg-dealt")
                   if f"{relation} {c}" in allowed]
        if len(matches) == 1:
            return relation, matches[0]
    if kind == "damage" and relation == "BOOSTS":
        name = {"basic": "basic-attack", "final": "final-dmg",
                "triplesteelshot-final-dmg": "triple-steel-shot-final-dmg"}.get(name, name)
        for candidate in (name, name + "-dmg"):
            if f"BOOSTS stat:{candidate}" in allowed:
                return relation, "stat:" + candidate
    if kind == "utility" and relation == "GRANTS":
        if name in {"rose-bloom", "rose-blooms", "pull"}:
            return "TRIGGERS", concept.removesuffix("s")
        if f"GAINS resource:{name}" in allowed:
            return "GAINS", "resource:" + name
    if concept == "resource:camera-batteries":
        return relation, "resource:camera-battery"
    if concept == "resource:short-darts":
        return relation, "resource:short-dart"
    if concept == "stat:attack" and re.search(r"\bATK\b", text):
        return relation, "stat:atk"
    compact = [item for item in allowed if item.replace("-", "") == f"{relation} {concept}"]
    if len(compact) == 1:
        return tuple(compact[0].split())
    return relation, concept
