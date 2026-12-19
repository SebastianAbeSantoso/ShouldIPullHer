from app.schema import Skill
from .common import BASE, field, groups

URL = BASE + "/database/skills/"
KINDS = {
    "Standard Attack": "basic",
    "Skill": "skill",
    "Ultimate": "ultimate",
    "Tactical Assault": "tactical",
    "Passive Skill": "passive",
}


def parse(page):
    for slug, group in groups(page):
        for row in group.xpath(".//details[@data-db-row]"):
            kind = field(row, "db-row__kind")
            yield Skill(
                id=f"{slug}.{KINDS[kind]}", character_id=slug, kind=kind,
                name=field(row, "db-row__name"), note=field(row, "db-row__text"),
                source=URL + "#" + row.attrib["id"],
            )
