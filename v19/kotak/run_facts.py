"""The facts test: the writer gets exactly the passages that a question's marks name, in v9's cards, with the original's prompt. No search."""
import json
import sys

import run_routes as R
from app.answer import Conversation
from papan.cards import Cards
from papan.paths import Paths


class Keep:
    """Keeps the prompt that the real client would send."""
    model = "none"

    def complete(self, prompt, *, system=None, max_tokens=2048):
        self.sent = dict(system=system, prompt=prompt, max_tokens=max_tokens)
        return "x [1]."


def prompt(facts, encoder, case):
    finder = Paths(facts, encoder, case["question"])
    maker = Cards(finder)
    ids = [i for part in maker.group(list(dict.fromkeys(g[0] for g in case["source_groups"]))).values() for i in part]
    text = maker.text(ids)
    info = R.info_for(finder, case["question"], [facts.index.evidence[i] for i in ids], text)
    info["pull"] = False
    client = Keep()
    Conversation(facts.index, encoder, "2026-12-22", client=client).generate(info, evaluate=True, max_tokens=2048)
    return dict(id=case["id"], ids=ids, tokens=finder.count(text), map=info["citation_map"], text=text, **client.sent)
