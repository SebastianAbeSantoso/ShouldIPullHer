import re

from app.schema import Motive
from .common import BASE, text

URL = BASE + "/database/motives/"
SERIES = re.compile(r"\d+(?:\.\d+)?(?:/\d+(?:\.\d+)?)+")


def expand(effect):
    series = SERIES.findall(effect)
    if not series or any(len(values.split("/")) != 5 for values in series):
        raise ValueError(f"Deret Attunement tidak valid: {effect}")
    return [
        SERIES.sub(lambda match: match[0].split("/")[index], effect)
        for index in range(5)
    ]


def parse(page):
    for card in page.find_class("db-card--motive"):
        role, stars = card.find_class("db-card__meta")[0].findall("span")
        hp, atk, substat = card.xpath(".//dl//dd")
        labels = [text(node) for node in card.xpath(".//dl//dt")]
        level = int(re.fullmatch(r"HP \(level (\d+)\)", labels[0])[1])
        if labels[1:] != [f"ATK (level {level})", "Sub-stat"]:
            raise ValueError(f"Label statistik berubah: {labels}")
        effect = text(card.find("details/summary"))
        link = card.find(".//h2/a")
        yield Motive(
            id=card.attrib["id"], name=text(link), source=URL + "#" + card.attrib["id"],
            character_class=text(role), rarity=text(stars).count("★"),
            hp=int(text(hp).replace(",", "")), atk=int(text(atk).replace(",", "")),
            stat_level=level, substat=text(substat),
            passive=text(card.find_class("db-card__passive")[0].find("b")),
            effect=effect, attunements=expand(effect),
        )
