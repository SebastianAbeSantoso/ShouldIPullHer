"""From a message to the right toolset.

1. FAISS scores the message before any model is called. High goes on, very low is declined by Python, and in between the model asks back once.
2. The model picks the route from a numbered menu. No regex and no word list decides here.
3. Every choice has its own small toolset, and the walk through the graph is the fallback.
"""
from app import intent

from .fill import SAY, names_in, one, shape
from .steps import Run

MENU = {"1": "team", "2": "pull", "3": "character", "4": "motive", "5": "comparison", "6": "none", "7": "outside"}
ASK = """Sort a Silver Palace player's message. Never answer it. Reply with the number of the one line that fits. Give two numbers only if the message asks for two different things.
1 = choose characters: who to add to a team, who helps or strengthens someone, or build a team
2 = decide whether to pull (summon, roll, spend, save) for a character or a Motive
3 = explain a character: what a skill, passive, Ultimate, attack or P rank does, or how two of them work
4 = Motives (Mysteries): which one a character should wear, or what one does
5 = compare: which of two characters deals more damage, or how two Motives differ
6 = none of these, but still about the game: rules, banners, pity, events, free selectors, elements, combat, or anything you can't place
7 = has nothing to do with Silver Palace. Only if you are sure. Short or vague messages can still be about the game."""
GAME = """Silver Palace is a gacha game. Players pull for characters and Motives (also called Mysteries), raise P ranks with copies, build teams of up to four, and fight with elements, Skills, Ultimates and Resonance."""
COMPARE = """What does this Silver Palace player compare? Never answer the message.
"damage" if they ask who or what deals more damage overall. "Motives" if they compare two Motives (Mysteries). "effects" for anything else."""
BACK = """A player of the game Silver Palace wrote something that can't be placed. Write ONE short question back, at most 20 words, in the language of the message.
Ask which character or Motive of the game they mean, or what they want to know about it. Don't answer the message and don't guess."""
AWAY = "I couldn't match this to Silver Palace. You can name a character or a Motive, or ask it in another way."
HIGH, LOW = 0.34, 0.18


def menu(ask, facts, message, topic=""):
    names = f"CHARACTERS: {', '.join(facts.chars)}\nMOTIVES: {', '.join(facts.motives)}"
    got = ask("menu", GAME + "\n\n" + ASK, "\n\n".join([names, *(["EARLIER TOPIC\n" + topic] if topic else []), SAY + message]),
              shape(dict(numbers={"type": "array", "minItems": 1, "maxItems": 2, "items": one(*MENU)})))
    return [MENU[n] for n in dict.fromkeys(got["numbers"])]


WANT = {"1": "team", "2": "get", "3": "comparison", "4": "subject", "5": "outside"}
WANTS = """Sort a Silver Palace player's message by what they want to end up with. Never answer it. Reply with one number.
1 = team: which characters to play together, chosen from those they own or plan to have. The result is a line-up or a filled slot.
2 = get a character: whether to spend something to obtain a character or a Motive, or which one to obtain, with pulls, pity, a banner or a free selector. The result is get, skip or which one. A named team is only background here.
3 = comparison: how two or more named things differ, or which does more, with nothing to obtain.
4 = object or subject: anything about one character, Motive, skill, upgrade or game rule, including the best Motive for one character, with no team to build.
5 = not a Silver Palace question. Only if you are sure. Short or vague messages can still be about the game.
If something would be obtained, choose 2, even when a team or two names are mentioned."""
MERGED = {"1": "team or get", "2": "comparison", "3": "subject", "4": "outside"}
MERGED_WANTS = """Sort a Silver Palace player's message by what they want to end up with. Never answer it. Reply with one number.
1 = team or get a character: which characters to play together, or whether to spend something to obtain a character or a Motive, or which one to obtain, with pulls, pity, a banner or a free selector. The result is a line-up, a filled slot, get, skip or which one.
2 = comparison: how two or more named things differ, or which does more, with nothing to obtain.
3 = object or subject: anything about one character, Motive, skill, upgrade or game rule, including the best Motive for one character, with no team to build.
4 = not a Silver Palace question. Only if you are sure. Short or vague messages can still be about the game.
If something would be obtained, choose 1, even when two names are mentioned."""


def want(ask, facts, message, topic="", merged=False):
    options, text = (MERGED, MERGED_WANTS) if merged else (WANT, WANTS)
    names = f"CHARACTERS: {', '.join(facts.chars)}\nMOTIVES: {', '.join(facts.motives)}"
    got = ask("menu", GAME + "\n\n" + text, "\n\n".join([names, *(["EARLIER TOPIC\n" + topic] if topic else []), SAY + message]), shape(dict(number=one(*options))))
    return options[got["number"]]


def gate(facts, message, near, topic="", pending=""):
    """"on", "ask" or "decline", with the score behind it. near(text) is one search in the existing index."""
    score = max(near(text) for text in dict.fromkeys([message, f"{topic} {message}".strip(), f"{pending} {message}".strip()]))
    named = names_in(message, facts) or intent.catalog_names(facts.graph, message)[0]
    if score >= HIGH:
        return "on", score
    return "decline" if pending or score < LOW and not named else "ask", score


def go(ask, facts, message, walk, near, topic="", pending=""):
    """walk(message, intent) is the original route: its fixed searches and the planner that walks the graph within its own limit of steps.

    pending is the earlier message if this one replies to a question that went back to the player. Nothing is asked back twice.
    """
    verdict, score = gate(facts, message, near, topic, pending)
    log = dict(score=round(score, 3), menu=[], ran=None, fell_back=None)
    whole = f"{pending}\n{message}" if pending else message
    if verdict == "on":
        log["menu"] = chosen = menu(ask, facts, whole, topic)
        if "outside" in chosen:
            verdict = "decline" if pending else "ask"
    if verdict != "on":
        log["ran"] = {"ask": "asked back", "decline": "declined"}[verdict]
        text = AWAY if verdict == "decline" else ask("ask back", BACK, SAY + message, shape(dict(question={"type": "string", "maxLength": 200})))["question"]
        return dict(text=text, sources={}, sent_back=[], still_wrong=[], asked_back=verdict == "ask"), log, None
    message = whole
    kind = next((k for k in ("pull", "team", "motive") if k in chosen), None)
    if kind:
        run = Run(ask, facts, message, kind, motives="motive" in chosen)
        result = run.go()
        if result:
            log["ran"] = "board"
            return result, log, run
        log.update(ran="walk", fell_back=run.missing)
        return walk(message, "lookup"), log, run
    if "comparison" in chosen:
        what = ask("compared", COMPARE, SAY + message, shape(dict(compares=one("damage", "Motives", "effects"))))["compares"]
        if what != "effects":
            log["ran"] = "comparison"
            return walk(message, {"damage": "damage_compare", "Motives": "attunement_compare"}[what]), log, None
        log["fell_back"] = "the comparison is about single effects, which its search doesn't cover"
    log["ran"] = "walk"
    return walk(message, "lookup"), log, None


def original(conversation, answer=True):
    """The original's searches and walk, with the intent from the menu in place of the one from its regex."""
    def walk(message, kind):
        saved, intent.route = intent.route, lambda query: kind
        try:
            info = conversation.prepare(message)
            if answer and not info.get("clarification"):
                conversation.generate(info)
            return dict(text=info.get("answer", ""), sources=info["sources"], sent_back=[], still_wrong=[], walked=info["trace"])
        finally:
            intent.route = saved
    return walk


class Chat:
    """One conversation: the last topic, and the message that waits for the player's reply. conversation is the original's own."""

    def __init__(self, conversation, ask, facts, near):
        self.conversation, self.ask, self.facts, self.near = conversation, ask, facts, near
        self.topic = ""

    def say(self, message):
        pending, self.conversation.pending = self.conversation.pending, ""
        result, log, _ = go(self.ask, self.facts, message, original(self.conversation), self.near, self.topic, pending)
        if result.get("asked_back"):
            self.conversation.pending = f"{pending}\n{message}".strip()
        elif log["ran"] != "declined":
            self.topic = message if not pending else f"{pending}\n{message}"
        return result, log
