"""How many of the 96 team effects in graph_team_effects.csv does an effects file have right?

    python check/check_96.py output/data/effects/2026-12-26.json [another file to compare with]

Claude made the list of 96 by reading the texts, so this measures how close a file is to Claude's reading.
The rules are the ones used on Dec 24. With them Qwen3.5 9B got 73, Qwen4 35B 85 and the frozen v19 92."""
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

ELEMENTS = "Ignis Fulmen Glacies Gravitas Radiatio Alba Ferrugo Physical".split()
CHANGES = {"damage": {"damage dealt"}, "ATK": {"ATK"}, "enemy takes more damage": {"damage taken"}, "ultimate charge": {"Ultimate charge"},
           "CRIT": {"CRIT", "Resonance"}, "enemy defence": {"DEF", "resistance"}, "shield": {"shield"}, "healing": {"healing"}}
REACHES = {"team": {"whole team", "teammates except self"}, "enemy": {"enemies"}, "one teammate": {"one teammate"}}
ALSO = {("morgane.psyche.2", "Resonance"), ("gratia.psyche.1", "self")}
ALSO_ELEMENT = {("susan.psyche.3", "Skill"), ("susan.psyche.3", "Skill DMG")} | {(r, "Resonance") for r in ("morgane.passive", "morgane.psyche.1", "morgane.psyche.2", "morgane.psyche.5", "rex.psyche.5", "gucia.psyche.1")}
numbers = lambda text: re.findall(r"\d+(?:\.\d+)?", text)


def verdict(item, effect):
    """right, element missing, wrong, or None when the effect is about something else."""
    record, wanted = item["record"], next((e for e in ELEMENTS if e in item["text"]), "")
    faults, first = [], numbers(item["text"])
    amount = not first or first[0] in numbers(effect["amount"])
    if effect["receiver"] not in REACHES[item["reaches"]] and (record, effect["receiver"]) not in ALSO:
        faults.append("receiver")
    elif effect["receiver"] in REACHES["team"] and item["reaches"] == "team" and (effect["receiver"] == "teammates except self") != ("ther characters" in item["text"]):
        faults.append("receiver")
    if effect["changes"] not in CHANGES[item["helps_with"]] and (record, effect["changes"]) not in ALSO:
        faults.append("change")
    if not amount:
        faults.append("amount")
    if faults:
        return "wrong" if len(faults) <= 2 and amount and first else None
    element = effect["element"].strip()
    if (wanted and not element) or ("Resonance" in item["text"] and "Resonance" not in element and effect["changes"] != "Resonance") or (record == "susan.psyche.3" and element not in ("Skill", "Skill DMG")):
        return "element missing"
    return "wrong" if element and element not in ("all", "any") and wanted != element and (record, element) not in ALSO_ELEMENT else "right"


def score(path):
    records, rank, out = json.loads(Path(path).read_text("utf8"))["records"], ["missed", "wrong", "element missing", "right"], []
    for item in csv.DictReader(open(Path(__file__).with_name("graph_team_effects.csv"), encoding="utf-8-sig")):
        if item["record"] == "motive-12043005":
            item["text"] = "6 more Radiatio DMG"
        found = [verdict(item, e) or "missed" for e in records[item["record"]].get("effects", [])]
        out.append((item["record"], item["helps_with"], item["text"][:60], max(found, key=rank.index, default="missed")))
    return out


if __name__ == "__main__":
    results = [score(p) for p in sys.argv[1:3]]
    for path, rows in zip(sys.argv[1:], results):
        print(path, "| right", sum(r[-1] == "right" for r in rows), "of", len(rows), dict(Counter(r[-1] for r in rows)))
    for a, b in zip(results[0], results[-1]):
        if a != b:
            print("  different:", *a[:3], "|", a[3], "->", b[3])
    if len(results) == 1:
        for r in results[0]:
            if r[-1] != "right":
                print("  ", *r)
