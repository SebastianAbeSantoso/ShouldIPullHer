"""Normalize the reviewed English catalogs into the same snapshot as scraped records."""
import json
import re
import unicodedata

from ..schema import Document, Link


def slug(label):
    plain = unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode()
    return re.sub("[^a-z0-9]+", "-", plain.lower()).strip("-")


def read(folder, tables):
    meta = json.loads((folder / "manifest.json").read_text("utf8"))
    urls = meta["sources"]
    names = {r.id: r.name for group in tables.values() for r in group}
    records = []

    def rows(table):
        lines = (folder / (table + ".jsonl")).read_text("utf8").splitlines()
        if len(lines) != meta["counts"][table]:
            raise ValueError(f"Unexpected row count in {table}")
        return map(json.loads, lines)

    def emit(kind, key, name, source, text, links, **details):
        records.append(Document(id=f"{kind}.{slug(key)}", category=kind, name=name,
                                source=source, text=text, links=links, **details))

    def link(rel, target, reverse=False):
        return Link(relation=rel, target=target, reverse=reverse)

    def rule(key):
        return link("GOVERNED_BY", "rule." + key)

    elements = ["element:" + r["attribute"].lower() for r in rows("resonances")]

    for r in rows("roles"):
        cid = r["character_id"]
        style = r["style"]
        links = [link("HAS_ROLE", cid, True), rule(slug(r["role"]))]
        if style.split()[0] in ("Skill", "Resonance"):
            links.append(rule(slug(style.split()[0]) + "-style"))
        emit("role", cid, names[cid] + " combat role", urls["roles"],
             f"{names[cid]} is a {style}. Role family: {r['role']}.", links)

    for r in rows("stats"):
        cid, level = r["character_id"], r["level"]
        values = []
        for stage in (["cap"] if level == 80 else ["before", "after"]):
            stats = r[stage]
            values.append(stage + " " + ", ".join(f"{k.upper()} {stats[k]}" for k in ("hp","atk","def")))
        emit("stats", f"{cid}-{level}", f"{names[cid]} level {level} base stats",
             urls["stats"].format(character_id=cid), "Potential Break. " + ". ".join(values),
             [link("HAS_STATS", cid, True), rule("atk")])

    for r in rows("builds"):
        cid = r["character_id"]
        links = [link("HAS_BUILD", cid, True)]
        lines = []
        for table, kind in (("implements","implement"), ("epiphanies","epiphany"), ("catalysts","catalyst")):
            lines.append(table.title() + " in suggested order: " + ", ".join(r[table]))
            links.extend(link("SUGGESTS_" + kind.upper(), kind + "." + slug(x)) for x in r[table])
        if mid := r["signature_motive_id"]:
            lines.append("Signature Motive: " + names[mid])
            links.append(link("SIGNATURE", mid))
        emit("build", cid, names[cid] + " equipment recommendations", urls["builds"], ". ".join(lines), links)

    for r in rows("implements"):
        emit("implement", r["name"], r["name"], urls["implements"],
             f"{r['required']}-piece effect. {r['effect']} Pieces: " + ", ".join(r["pieces"]),
             [link("HAS_PIECE", "piece:" + slug(piece)) for piece in r["pieces"]])
    for r in rows("epiphanies"):
        emit("epiphany", r["name"], r["name"], urls["epiphanies"],
             "Main stats: " + ", ".join(r["main_stats"]) + ". " + r["effect"], [rule("epiphany-slot")])
    for r in rows("catalysts"):
        emit("catalyst", r["name"], r["name"], urls["catalysts"],
             r["group"] + ". " + r["effect"], [rule("catalyst-trigger"), rule("catalyst-capacity"),
             link("HAS_GROUP", "group:" + slug(r["group"]))])
    for r in rows("resonances"):
        emit("resonance", r["attribute"], r["name"], urls["resonances"],
             r["trigger"] + " triggers " + r["name"] + ". " + r["effect"],
             [link("HAS_RESONANCE", "element:" + r["attribute"].lower(), True), rule("resonance-meter")])
    for r in rows("selectors"):
        kind, event = r["kind"], r["event"]
        pool = r["eligible"]
        if len(set(pool)) != len(pool) or not 0 < r["choose"] <= len(pool):
            raise ValueError(f"Invalid selector: {event}")
        emit("selector", event + "-" + kind, event + " free 5-star " + kind + " selector",
             urls["selectors"], f"Only for this event. Choose {r['choose']} {kind} from: " +
             ", ".join(names[x] for x in pool) + ".",
             [link("HAS_SELECTOR", "event:" + slug(event), True)] +
             [link("ELIGIBLE_" + kind.upper(), x) for x in pool])
    for r in rows("banners"):
        name = r["name"]
        links = [link("USES", "currency:" + slug(r["currency"]))]
        if name == "Limited-Time Repertoire":
            links.append(rule("limited-counter"))
        rates = ", ".join(f"{k.replace('_pct','').replace('_',' ')} {v}%"
                          for k,v in r.items() if k.endswith("_pct") and v is not None)
        emit("banner", name, name + " banner", urls["banners"],
             f"{r['currency']}. Guaranteed {r['guarantee']} {r['reward_type']} within {r['guarantee_pulls']} pulls. "
             f"Rates: {rates}. Counter distance is separate from available pulls.", links,
             reward_type=r["reward_type"])
    for r in rows("mechanics"):
        key = r["id"]
        links = [link("HAS_RULE", "topic:combat-and-equipment", True)]
        if key == "phase-transition":
            links += [link("HAS_RULE", element, True) for element in elements]
        emit("rule", key, key.replace("-", " ").title(), urls[r["source"]], r["rule"], links)
    if len(records) != sum(meta["counts"].values()):
        raise ValueError("Incomplete curated import")
    return records
