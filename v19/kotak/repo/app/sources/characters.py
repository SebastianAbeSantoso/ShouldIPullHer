from app.schema import Character
from .common import BASE, field, groups, text


def parse(page, load):
    for slug, group in groups(page):
        link = group.find("h2/a")
        url = BASE + link.get("href")
        profile = load(f"char-{slug}", url)
        element, role, stars = group.find_class("db-chips")[0].findall("span")
        yield Character(
            id=slug, name=text(link), attribute=text(element), character_class=text(role),
            rarity=text(stars).count("★"), profile=field(profile, "entity-lead"), source=url,
        )
