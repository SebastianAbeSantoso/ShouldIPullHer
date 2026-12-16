import argparse, json, re, textwrap, time
from pathlib import Path
from urllib.parse import urljoin
from datetime import date
import requests
from bs4 import BeautifulSoup

URL = "https://silverpalace.life/database/skills/"
BASE = Path(__file__).resolve().parent


def page(url, file, cache):
    path = cache / file
    if not path.exists():
        time.sleep(1)
        r = requests.get(url, timeout=60)
        r.raise_for_status()
        path.write_bytes(r.content)
    return BeautifulSoup(path.read_bytes(), "html.parser", from_encoding="utf-8")


def collect(cache):
    cache.mkdir(exist_ok=True, parents=True)
    roster, raw = [], {}
    groups = page(URL, "skills.html", cache).select(".db-group")
    for group in groups:
        name, element, role, stars = list(group.h2.stripped_strings)
        href = group.h2.a["href"]
        slug = href.strip("/").split("/")[-1]
        url = urljoin(URL, href)
        profile = page(url, "char-" + slug + ".html", cache)
        rating = re.search(r"[0-9]+", stars)
        rarity = int(rating.group()) if rating else sum(stars.count(c) for c in "★⭐?*")
        if not rarity:
            raise ValueError(f"Rarity tidak dikenali: {stars!r}")
        skills, nodes = [], []
        raw[name] = {
            "profile": profile.select_one(".entity-lead").get_text(" ", strip=True),
            "skills": {},
            "psyche": {},
        }
        rows = group.select("details.db-row")
        for row in rows:
            kind = row.select_one(".db-row__kind").text.strip()
            title = row.select_one(".db-row__name").text.strip()
            raw[name]["skills"][title] = row.select_one(".db-row__text").get_text(
                " ", strip=True
            )
            skills.append(dict(kind=kind, name=title, note=raw[name]["skills"][title]))
        for item in profile.select(".kit__psyche li"):
            index, title = item.h4.get_text("|", strip=True).split("|", 1)
            nodes.append(dict(level=int(index), name=title))
            raw[name]["psyche"][title] = item.select_one(".db-text").get_text(" ", strip=True)
        if not skills or not raw[name]["profile"] or any(not x["note"] for x in skills):
            raise ValueError(f"Periksa struktur halaman {name}")
        roster.append(
            dict(
                id=slug,
                name=name,
                attribute=element,
                character_class=role,
                rarity=rarity,
                profile=raw[name]["profile"],
                source=url,
                skills=skills,
                psyche=nodes,
            )
        )
    if not roster:
        raise ValueError("Daftar karakter kosong. Periksa struktur situs.")
    return roster, raw


KINDS = {
    "Standard Attack": "basic",
    "Skill": "skill",
    "Ultimate": "ultimate",
    "Tactical Assault": "tactical",
    "Passive Skill": "passive",
}


def export(roster, folder):
    folder.mkdir(exist_ok=True, parents=True)
    obj = dict(snapshot=date.today().isoformat(), skill_source=URL, characters=roster)
    blocks = []
    for c in roster:

        def add(key, label, body):
            header = f"[{c['id']}.{key}] {c['name']} | {label}"
            body = " ".join(body.split())
            for i, part in enumerate(textwrap.wrap(body, width=295 - len(header)), 1):
                prefix = header if i == 1 else header.replace("]", f".{i}]", 1)
                blocks.append(f"{prefix}\n{part}")

        add(
            "profile",
            "Profile",
            f"Attribute: {c['attribute']}. Class: {c['character_class']}. Rarity: {c['rarity']} stars. {c['profile']}",
        )
        used = set()
        for i, skill in enumerate(c["skills"], 1):
            key = KINDS.get(skill["kind"], f"ability{i}")
            if key in used:
                key += str(i)
            used.add(key)
            add(key, skill["kind"] + " - " + skill["name"], skill["note"])
        if c["psyche"]:
            add("psyche", "Psyche", " / ".join(f"P{n['level']} {n['name']}" for n in c["psyche"]))
    (folder / "characters.json").write_text(
        json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf8"
    )
    (folder / "characters.txt").write_text("\n\n".join(blocks) + "\n", encoding="utf8")
    print(
        f"{len(roster)} karakter | {sum(len(c['skills']) for c in roster)} kemampuan | "
        f"{sum(len(c['psyche']) for c in roster)} Psyche | {len(blocks)} bagian"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cache", type=Path, default=BASE / "refresh" / date.today().isoformat())
    a = p.parse_args()
    roster, raw = collect(a.cache)
    export(roster, BASE / "data")
    (a.cache / "source_detail.json").write_text(
        json.dumps(raw, indent=2, ensure_ascii=False), encoding="utf8"
    )
