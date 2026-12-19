from app.schema import Psyche
from .common import BASE, field, groups

URL = BASE + "/database/psyche/"


def parse(page):
    for slug, group in groups(page):
        for row in group.xpath(".//li[@data-db-row]"):
            level = int(field(row, "db-card__idx"))
            yield Psyche(
                id=f"{slug}.psyche.{level}", character_id=slug, level=level,
                name=field(row, "db-card__name"), note=field(row, "db-text"),
                source=URL + "#" + group.attrib["id"],
            )
