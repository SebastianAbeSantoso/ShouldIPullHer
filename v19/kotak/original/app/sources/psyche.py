from app.schema import Psyche
from .common import BASE, field, groups

URL = BASE + "/database/psyche/"


def parse(page):
    for slug, group in groups(page):
        for row in group.xpath(".//li[@data-db-row]"):
            icons = row.find_class("psyche-icon")
            rank = icons[0].get("alt") if icons else field(row, "db-card__idx")
            if not rank or not rank.isdecimal() or not 1 <= int(rank) <= 6:
                raise ValueError(f"Invalid Psyche rank for {slug}: {rank!r}")
            level = int(rank)
            yield Psyche(
                id=f"{slug}.psyche.{level}", character_id=slug, level=level,
                name=field(row, "db-card__name"), note=field(row, "db-text"),
                source=URL + "#" + group.attrib["id"],
            )
