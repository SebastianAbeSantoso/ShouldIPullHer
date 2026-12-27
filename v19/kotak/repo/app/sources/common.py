import re

BASE = "https://silverpalace.life"


def text(node):
    return " ".join(" ".join(node.itertext()).split())


def field(node, key):
    parts = node.find_class(key)
    if not parts:
        raise ValueError(f"Elemen {key} tidak ditemukan")
    return text(parts[0])


def groups(page):
    for group in page.xpath("//*[@data-db-group]"):
        link = group.find("h2/a")
        match = re.fullmatch(r"/characters/([a-z0-9-]+)/(?:skills/)?", link.get("href"))
        if not match:
            raise ValueError(f"Tautan karakter tidak dikenali: {link.get('href')}")
        yield match[1], group


def check_count(page, records):
    count = text(page.xpath("//*[@data-db-count]")[0])
    expected = int(re.search(r"of (\d+)", count)[1])
    if len(records) != expected or not expected:
        raise ValueError(f"Katalog tidak lengkap: {len(records)} dari {expected}")
    return records
