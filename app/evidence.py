import re
from dataclasses import dataclass

from .embeddings import LIMIT


@dataclass(frozen=True)
class Evidence:
    id: str
    record_id: str
    title: str
    text: str
    source: str
    start: int
    end: int

    @property
    def passage(self):
        return f"{self.title}\n{self.text}"


def descriptions(tables):
    owners = {c.id: c for c in tables["characters"]}
    for c in owners.values():
        yield c, f"{c.name} | {c.attribute} | {c.character_class} | {c.rarity} stars", c.profile
    for s in tables["skills"]:
        yield s, f"{owners[s.character_id].name} | {s.kind} - {s.name}", s.note
    for p in tables["psyche"]:
        yield p, f"{owners[p.character_id].name} | Psyche P{p.level} - {p.name}", p.note
    for m in tables["motives"]:
        title = (
            f"{m.name} | {m.rarity} stars | {m.character_class} Motive | {m.passive} | "
            f"Level {m.stat_level}: HP {m.hp}, ATK {m.atk} | {m.substat} | Attunement 1-5"
        )
        yield m, title, m.effect


def spans(tokenizer, title, body, limit=LIMIT):
    capacity = limit - len(tokenizer.encode(title).ids)
    if capacity < 1:
        raise ValueError(f"Judul terlalu panjang: {title}")
    offsets = tokenizer.encode(body, add_special_tokens=False).offsets
    if not offsets:
        raise ValueError(f"Teks tidak dapat diproses: {title}")
    start = 0
    pos = 0
    while pos < len(offsets):
        stop = min(pos + capacity, len(offsets))
        if stop == len(offsets):
            end = len(body)
        else:
            edge = offsets[stop][0]
            sentences = list(re.finditer(r"[.!?]\s+", body[start:edge]))
            if sentences:
                end = start + sentences[-1].end()
            else:
                end = body.rfind(" ", start + 1, edge) + 1
                if end <= start:
                    end = edge
        if end <= start or len(tokenizer.encode(title + "\n" + body[start:end]).ids) > limit:
            raise ValueError(f"Tidak dapat memotong teks: {title}")
        yield start, end
        start = end
        while pos < len(offsets) and offsets[pos][0] < start:
            pos += 1


def make_evidence(tables, tokenizer):
    items = []
    for record, title, body in descriptions(tables):
        for number, (start, end) in enumerate(spans(tokenizer, title, body), 1):
            key = record.id if number == 1 else f"{record.id}.{number}"
            items.append(Evidence(key, record.id, title, body[start:end], str(record.source), start, end))
    if len({item.id for item in items}) != len(items):
        raise ValueError("ID bukti ganda")
    return items
