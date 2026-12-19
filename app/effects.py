import json
import re
from dataclasses import dataclass
from functools import cache
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .evidence import descriptions
from .ingest import ROOT, read_snapshot
from .llm import ChatClient
from .schema import Character

PROMPT = Path(__file__).with_name("extraction.txt").read_text(encoding="utf-8").strip()
KINDS = {
    "DEALS": {"damage"}, "BOOSTS": {"damage", "stat"}, "REDUCES": {"stat", "damage"},
    "GRANTS": {"utility"}, "BLOCKS": {"utility"}, "GAINS": {"resource"},
    "SPENDS": {"resource"}, "REFUNDS": {"resource"}, "STARTS": {"state"},
    "REQUIRES": {"state"}, "ENDS": {"state"}, "TRIGGERS": {"action"},
    "PREVENTS": {"action"},
}


class Effect(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    lines: list[int] = Field(min_length=1)
    concept: str = Field(pattern=r"^[a-z]+:[a-z0-9]+(-[a-z0-9]+)*$")
    relation: str = Field(json_schema_extra={"enum": list(KINDS)})
    target: Literal["self", "team", "teammate", "enemy", "all_enemies"]
    trigger: str | None = Field(default=None, min_length=1)
    value: str | None = Field(default=None, pattern=r"^\d+(\.\d+)?(/\d+(\.\d+)?)*%?$")
    seconds: float | None = Field(default=None, gt=0)
    interval: float | None = Field(default=None, gt=0)
    cooldown: float | None = Field(default=None, gt=0)
    max_stacks: int | None = Field(default=None, gt=0)

    def check(self, text):
        kind, name = self.concept.split(":")
        if kind not in KINDS.get(self.relation, set()):
            raise ValueError("Pasangan relasi dan konsep tidak dikenal")
        if kind == "damage" and name not in {
            "ignis", "gravitas", "glacies", "radiatio", "fulmen", "alba", "ferrugo",
        }:
            raise ValueError("Jenis kerusakan tidak dikenal")
        if kind != "utility":
            source = "-" + "-".join(re.findall(r"[a-z0-9]+", text.lower())) + "-"
            if f"-{name}-" not in source:
                raise ValueError("Nama konsep tidak ada di sumber")
            if kind == "stat" and name in {"resonance", "crit", "ultimate"}:
                raise ValueError("Nama statistik belum lengkap")
        if self.trigger and self.trigger not in text:
            raise ValueError("Pemicu tidak ada di sumber")
        if self.value:
            numbers = re.findall(r"(?<![\w./])\d+(?:\.\d+)?(?:/\d+(?:\.\d+)?)*%?(?![\w/])", text)
            if self.value not in numbers:
                raise ValueError("Nilai tidak sesuai sumber")
        durations = {float(s) for s in re.findall(r"(?<![\d./])(\d+(?:\.\d+)?)s\b", text)}
        if "per second" in text or "every second" in text:
            durations.add(1.0)
        for seconds in (self.seconds, self.interval, self.cooldown):
            if seconds is not None and seconds not in durations:
                raise ValueError("Waktu tidak sesuai sumber")
        if self.max_stacks is not None and not re.search(
            rf"(?<![\w./]){self.max_stacks}\s+(?:times|stacks?)\b", text, re.I
        ):
            raise ValueError("Batas lapis tidak sesuai sumber")


class Response(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    effects: list[dict]
    flavor: list[int] = Field(default_factory=list)


@cache
def output_schema():
    schema = Response.model_json_schema()
    schema["properties"]["effects"]["items"] = Effect.model_json_schema()
    return schema


@dataclass
class Extraction:
    effects: list[tuple[Effect, int, int]]
    review: list[tuple[int, int, str]]


def sentences(body):
    starts = [0]
    for boundary in re.finditer(r"(?<=[.!?])\s+", body):
        if not body.startswith(("Effect stacks", "This effect", "CD:"), boundary.end()):
            starts.append(boundary.end())
    starts.append(len(body))
    return [(a, a + len(body[a:b].rstrip())) for a, b in zip(starts, starts[1:]) if a < b]


def prompt_for(title, body):
    lines = [f"{i}. {body[a:b]}" for i, (a, b) in enumerate(sentences(body), 1)]
    return "\n".join([PROMPT, title, *lines, "Output:"])


def validate_answer(body, answer):
    answer = answer.strip()
    if answer.startswith("```") and answer.endswith("```"):
        answer = answer[3:-3].removeprefix("json").strip()
    try:
        response = Response.model_validate_json(answer)
    except ValidationError:
        return Extraction([], [(0, len(body), "Format JSON model tidak valid")])
    spans = sentences(body)
    valid = set(range(1, len(spans) + 1))
    covered = set(response.flavor)
    if not covered <= valid:
        return Extraction([], [(0, len(body), "Nomor kalimat narasi tidak valid")])
    effects, review = [], []
    rejected = set()
    for proposal in response.effects:
        start, end = 0, len(body)
        lines = proposal.get("lines")
        if (isinstance(lines, list) and lines and all(type(i) is int for i in lines)
                and set(lines) <= valid):
            start, end = spans[min(lines) - 1][0], spans[max(lines) - 1][1]
        else:
            lines = []
        try:
            fact = Effect.model_validate(proposal)
            if not lines or lines != list(range(lines[0], lines[-1] + 1)):
                raise ValueError("Nomor kalimat efek tidak valid atau terputus")
            if set(lines).intersection(response.flavor):
                raise ValueError("Kalimat efek juga ditandai sebagai narasi")
            fact.check(body[start:end])
        except ValidationError as error:
            issue = error.errors(include_input=False)[0]
            review.append((start, end, f"{issue['loc'][0]}: {issue['msg']}"))
        except ValueError as error:
            review.append((start, end, str(error)))
        else:
            covered.update(lines)
            if (fact, start, end) not in effects:
                effects.append((fact, start, end))
            continue
        rejected.update(lines)
    for number in sorted(valid - covered - rejected):
        review.append((*spans[number - 1], "Kalimat belum terpetakan"))
    return Extraction(effects, review)


def fingerprint(data):
    return sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def configuration(client):
    return {"model": client.model, "provider": fingerprint(client.url),
            "prompt": fingerprint(PROMPT), "schema": fingerprint(output_schema())}


def cache_file(client, record, title, body):
    key = fingerprint([configuration(client), record.id, prompt_for(title, body)])
    return ROOT / "cache" / "effects" / f"{key}.json"


def read_cache(path, body):
    data = json.loads(path.read_text(encoding="utf-8"))
    if data["key"] != path.stem or fingerprint(data["answer"]) != data["checksum"]:
        raise ValueError(f"Cache ekstraksi berubah: {path.name}")
    return validate_answer(body, data["answer"])


def load_extractions(tables, allow_partial=False):
    client = ChatClient.for_effects()
    results, missing = {}, []
    for record, title, body in descriptions(tables):
        if isinstance(record, Character):
            continue
        path = cache_file(client, record, title, body)
        if path.is_file():
            results[record.id] = read_cache(path, body)
        else:
            missing.append(record.id)
    if missing and not allow_partial:
        raise ValueError(
            f"{len(missing)} entri belum diproses oleh {client.model}. "
            "Jalankan extract atau gunakan build --allow-partial."
        )
    return results, {**configuration(client), "processed": len(results), "pending": len(missing)}


def extract_one(client, record, title, body, refresh=False):
    path = cache_file(client, record, title, body)
    if path.exists() and not refresh:
        return read_cache(path, body), True
    prompt = prompt_for(title, body)
    candidates = []
    for _ in range(2):
        answer = client.complete(prompt, output_schema())
        result = validate_answer(body, answer)
        candidates.append((result, answer))
        issues = [reason for _, _, reason in result.review if reason != "Kalimat belum terpetakan"]
        if not issues:
            break
        prompt += (
            "\nCorrection: only use fields explicitly supported by the cited line. "
            "Omit cooldown unless that line specifies a cooldown. Omit value unless it is "
            "a number or percentage. Do not turn flavor text into effects. "
            "Include every direct damage and state change. Return only corrected JSON."
        )
    result, answer = max(candidates, key=lambda pair: (len(pair[0].effects), -len(pair[0].review)))
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"key": path.stem, "record_id": record.id, **configuration(client),
            "checksum": fingerprint(answer), "answer": answer}
    with TemporaryDirectory(dir=path.parent) as temp:
        tmp = Path(temp) / path.name
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    return result, False


def extract(snapshot, record_ids=None, refresh=False):
    client = ChatClient.for_effects()
    rows = [(r, title, body) for r, title, body in descriptions(read_snapshot(snapshot))
            if not isinstance(r, Character)]
    requested = set(record_ids or ())
    if unknown := requested - {r.id for r, _, _ in rows}:
        raise ValueError(f"ID ekstraksi tidak dikenal: {sorted(unknown)}")
    if requested:
        rows = [row for row in rows if row[0].id in requested]
    counts = {"cached": 0, "extracted": 0, "effects": 0, "needs_review": 0}
    for i, (record, title, body) in enumerate(rows, 1):
        result, cached = extract_one(client, record, title, body, refresh)
        counts["cached" if cached else "extracted"] += 1
        counts["effects"] += len(result.effects)
        counts["needs_review"] += len(result.review)
        if not cached:
            print(f"{i}/{len(rows)} {record.id}: {len(result.effects)} efek, "
                  f"{len(result.review)} tinjauan", flush=True)
    return counts
