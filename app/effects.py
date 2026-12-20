import json
import re
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .choices import choices, legacy_choice
from .evidence import SENTENCE_BREAK, descriptions
from .ingest import ROOT, read_snapshot
from .llm import ChatClient
from .schema import Character

PROMPT = Path(__file__).with_name("extraction.txt").read_text(encoding="utf-8").strip()
LEGACY_PROMPT = Path(__file__).with_name("extraction-v1.txt").read_text(encoding="utf-8").strip()
LEGACY_SCHEMA = "b01dfe14de1eb258abb0a841dbf9a15aee717e98b97b05cdb4f2e7b6d0070c5b"
NUMBER = re.compile(r"(?<![\w./])\d+(?:\.\d+)?(?:/\d+(?:\.\d+)?)*%?(?![\w/])")
STACKS = re.compile(r"\b(?:stack(?:s|ing)? up to|up to a maximum of|max stacks?:?)\s+(\d+)\s+(?:times|stacks?)\b", re.I)
FORMULA = re.compile(r"\b\d+(?:\.\d+)? \+ \d+(?:\.\d+)?% of (?:their |the )?(?:own )?(?:DEF|ATK|Max HP)\b", re.I)
CAPACITY = re.compile(r"\bMaxi? [A-Za-z -]+:\s*\d+(?:\.\d+)?", re.I)
CONDITION = re.compile(r"\b(?:when|if|while|after|upon|during|at the end of)\b[^,;!?]*", re.I)
INPUT = re.compile(r"\b(?:press|hold) (?:Basic Attack|Skill|Parry|Ultimate)\b", re.I)
CHANGE = re.compile(
    r"\b(?:dmg|damage|deal\w*|grant\w*|gain\w*|expend\w*|consum\w*|recover\w*|"
    r"restor\w*|increase\w*|reduce\w*|build\w*|enter\w*|activat\w*|negat\w*|"
    r"generat\w*|pull\w*|heal\w*|per second|every|immun\w*|stacks?|mark\w*|"
    r"convert\w*|replenish\w*|spend\w*|lose\w*|refund\w*|boost\w*|prevent\w*|"
    r"apply|applies|costs?|creates?|spawns?|blocks?|ends? the state)\b|%", re.I)


def values(text):
    text = re.sub(r"\bLv\.\s*\d+", "", CAPACITY.sub("", text), flags=re.I)
    return set(NUMBER.findall(text))


def context(text):
    """Describe source roles. A condition or input may accompany an effect."""
    roles = []
    if CAPACITY.search(text) or re.fullmatch(r"[^.!?]+ lasts [\d.]+s\.?", text, re.I):
        roles.append("property")
    if CONDITION.search(text) or re.search(r"\b(?:Lv\.\s*\d+|\d+(?:st|nd|rd|th))\b", text, re.I):
        roles.append("condition")
    if INPUT.search(text):
        roles.append("instruction")
    return roles


def context_only(text):
    roles = context(text)
    if CHANGE.search(CAPACITY.sub("", text)):
        return False
    return ("instruction" in roles or "property" in roles
            or bool(re.fullmatch(r"(?:Charge )?Lv\.\s*\d+\.?", text, re.I)))


def timings(text):
    result = {"seconds": set(), "interval": set(), "cooldown": set()}
    for match in re.finditer(r"(?<![\w./])(\d+(?:\.\d+)?)s\b", text):
        before = text[:match.start()].lower().rstrip()
        if re.search(r"(?:\bcd:|\bcooldown:?|\bcan trigger[^.!?]{0,40}every)$", before):
            field = "cooldown"
        elif before.endswith(("every", "per")):
            field = "interval"
        elif re.search(r"\b(?:for|lasts?|duration:?|for the next|up to|within|during|next)$", before):
            field = "seconds"
        else:
            continue
        result[field].add(float(match[1]))
    if re.search(r"\b(?:per|every) second\b", text, re.I):
        result["interval"].add(1)
    result["max_stacks"] = {int(n) for n in STACKS.findall(text)}
    return result


class Effect(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    lines: list[int] = Field(min_length=1)
    concept: str = Field(pattern=r"^[a-z]+:[a-z0-9]+(-[a-z0-9]+)*$")
    relation: str
    target: Literal["self", "team", "teammate", "enemy", "all_enemies"]
    trigger: str | None = Field(default=None, min_length=1)
    value: str | None = Field(default=None, pattern=r"^\d+(\.\d+)?(/\d+(\.\d+)?)*%?$")
    formula: str | None = None
    seconds: float | None = Field(default=None, gt=0)
    interval: float | None = Field(default=None, gt=0)
    cooldown: float | None = Field(default=None, gt=0)
    max_stacks: int | None = Field(default=None, gt=0)

    def check(self, text):
        if f"{self.relation} {self.concept}" not in choices(text):
            raise ValueError("Pilihan efek tidak didukung kutipan")
        if self.concept == "stat:dmg-dealt" and self.target in {"enemy", "all_enemies"}:
            raise ValueError("Penerima bonus DMG tidak sesuai")
        if self.trigger and self.trigger not in text:
            raise ValueError("Pemicu tidak ada di sumber")
        if self.value and self.value not in values(text):
            raise ValueError("Nilai tidak sesuai sumber")
        if self.formula and (self.formula not in FORMULA.findall(text) or self.value is not None):
            raise ValueError("Formula tidak sesuai sumber")
        if self.concept == "utility:healing" and FORMULA.search(text) and not self.formula:
            raise ValueError("Missing healing formula")
        limits = timings(text)
        if self.relation == "BOOSTS" and limits["max_stacks"] and self.max_stacks is None:
            raise ValueError("Missing max_stacks for stacking bonus")
        for field, allowed in limits.items():
            value = getattr(self, field)
            if value is not None and value not in allowed:
                raise ValueError(f"{field} tidak sesuai sumber")


class Response(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    effects: list[dict]
    flavor: list[int] = Field(default_factory=list)


def output_schema(body):
    schema = Response.model_json_schema()
    item = Effect.model_json_schema()
    fields = item["properties"]
    del fields["relation"], fields["concept"]
    options = list(choices(body))
    item["properties"] = {"choice": {"type": "string", "enum": options}, **fields}
    fields = item["properties"]
    item["required"] = ["choice", "lines", "target"]
    spans = sentences(body)
    eligible = [i for i, (a, b) in enumerate(spans, 1) if not context_only(body[a:b])]
    fields["lines"]["items"] = {"type": "integer", "enum": eligible}
    narrative = sorted(set(eligible) - numeric_lines(body))
    if narrative:
        schema["properties"]["flavor"]["items"] = {"type": "integer", "enum": narrative}
    else:
        schema["properties"]["flavor"] = {"const": []}
    for key, allowed in {"value": values(body), "formula": set(FORMULA.findall(body)),
                        **timings(body)}.items():
        if not allowed:
            del fields[key]
        else:
            kind = "string" if key in {"value", "formula"} else "integer" if key == "max_stacks" else "number"
            fields[key] = {"type": kind, "enum": sorted(allowed)}
    effects = schema["properties"]["effects"]
    if options and eligible:
        effects["items"] = item
    else:
        effects["maxItems"] = 0
    return schema


@dataclass
class Extraction:
    effects: list[tuple[Effect, int, int]]
    review: list[tuple[int, int, str]]
    context: list[dict] = field(default_factory=list)


def sentences(body, legacy=False):
    starts = [0]
    splitter = re.compile(r"(?<=[.!?])\s+") if legacy else SENTENCE_BREAK
    for boundary in splitter.finditer(body):
        if not body.startswith(("Effect stacks", "This effect", "CD:"), boundary.end()):
            starts.append(boundary.end())
    starts.append(len(body))
    return [(a, a + len(body[a:b].rstrip())) for a, b in zip(starts, starts[1:]) if a < b]


def numeric_lines(body, legacy=False):
    return {i for i, (start, end) in enumerate(sentences(body, legacy), 1)
            if re.search(r"\d", body[start:end])}


def prompt_for(title, body, legacy=False):
    spans = sentences(body, legacy)
    lines = [f"{i}. {body[a:b]}" for i, (a, b) in enumerate(spans, 1)]
    if legacy:
        return "\n".join([LEGACY_PROMPT, title, *lines, "Output:"])
    menu = "\n".join(choices(body)) or "(no choices, return an empty effects array)"
    limits = [f"{key}: {sorted(values)}" for key, values in timings(body).items() if values]
    reserved = {i for i, (a, b) in enumerate(spans, 1) if context_only(body[a:b])}
    for i in sorted(reserved):
        a, b = spans[i - 1]
        lines[i - 1] += " [context only: " + ", ".join(context(body[a:b])) + "]"
    if priority := numeric_lines(body) - reserved:
        limits.append(f"Check for mechanics, never label as flavor: {sorted(priority)}")
    if formulas := FORMULA.findall(body):
        limits.append(f"formula: {formulas}")
    return "\n".join([PROMPT, "Menu:", menu, *limits, "Input:", title, *lines, "Output:"])


def validate_answer(body, answer, *, legacy=False):
    answer = answer.strip()
    if answer.startswith("```") and answer.endswith("```"):
        answer = answer[3:-3].removeprefix("json").strip()
    try:
        response = Response.model_validate_json(answer)
    except ValidationError:
        return Extraction([], [(0, len(body), "Format JSON model tidak valid")])
    spans = sentences(body, legacy)
    valid = set(range(1, len(spans) + 1))
    covered = set(response.flavor)
    if not covered <= valid:
        return Extraction([], [(0, len(body), "Nomor kalimat narasi tidak valid")])
    priority = numeric_lines(body, legacy)
    covered -= priority
    notes = []
    reserved = set()
    if not legacy:
        for i, (a, b) in enumerate(spans, 1):
            text = body[a:b]
            if roles := context(text):
                only = context_only(text)
                notes.append(dict(line=i, roles=roles, start=a, end=b, text=text, context_only=only))
                if only:
                    reserved.add(i)
        covered.update(reserved)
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
            text = body[start:end]
            if legacy:
                relation, concept = proposal.get("relation"), proposal.get("concept")
                if isinstance(relation, str) and isinstance(concept, str) and ":" in concept:
                    relation, concept = legacy_choice(relation, concept, text)
                    proposal.update(relation=relation, concept=concept)
                if "interval" in proposal and "cooldown" not in proposal:
                    times = timings(text)
                    if not times["interval"] and proposal["interval"] in list(times["cooldown"]):
                        proposal["cooldown"] = proposal.pop("interval")
            else:
                choice = proposal.pop("choice", None)
                if choice not in choices(body) or "concept" in proposal or "relation" in proposal:
                    raise ValueError("Pilihan efek tidak tersedia di menu")
                proposal["relation"], proposal["concept"] = choice.split()
            fact = Effect.model_validate(proposal)
            if not lines or lines != list(range(lines[0], lines[-1] + 1)):
                raise ValueError("Nomor kalimat efek tidak valid atau terputus")
            if set(lines).intersection(response.flavor):
                raise ValueError("Kalimat efek juga ditandai sebagai narasi")
            if reserved.intersection(lines):
                raise ValueError("Context-only line cited as an effect")
            fact.check(body[start:end])
            if re.match(r"^(When|While|If|After|Upon)\b[^.!?]*,", text) and not fact.trigger:
                raise ValueError("Missing trigger for conditional effect")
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
        reason = "Kalimat belum terpetakan"
        if number in priority:
            reason = "Kalimat berangka belum memiliki efek yang lolos"
        review.append((*spans[number - 1], reason))
    return Extraction(effects, review, notes)


def fingerprint(data):
    return sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def configuration(client, legacy=False):
    return {"model": client.model, "provider": fingerprint(client.url),
            "prompt": fingerprint(LEGACY_PROMPT if legacy else PROMPT),
            "schema": LEGACY_SCHEMA if legacy else "menu-v3"}


def cache_file(client, record, title, body, legacy=False):
    parts = [configuration(client, legacy), record.id, prompt_for(title, body, legacy)]
    if not legacy:
        parts.append(output_schema(body))
    return ROOT / "cache" / "effects" / f"{fingerprint(parts)}.json"


def read_cache(path, body, *, legacy=False):
    data = json.loads(path.read_text(encoding="utf-8"))
    if data["key"] != path.stem or fingerprint(data["answer"]) != data["checksum"]:
        raise ValueError(f"Cache ekstraksi berubah: {path.name}")
    return validate_answer(body, data["answer"], legacy=legacy)


def load_extractions(tables, allow_partial=False):
    client = ChatClient.for_effects()
    results, missing = {}, []
    previous = 0
    for record, title, body in descriptions(tables):
        if isinstance(record, Character):
            continue
        path = cache_file(client, record, title, body)
        legacy = not path.is_file()
        if legacy:
            path = cache_file(client, record, title, body, legacy=True)
        if path.is_file():
            results[record.id] = read_cache(path, body, legacy=legacy)
            previous += int(legacy)
        else:
            missing.append(record.id)
    if missing and not allow_partial:
        raise ValueError(
            f"{len(missing)} entri belum diproses oleh {client.model}. "
            "Jalankan extract atau gunakan build --allow-partial."
        )
    meta = configuration(client, legacy=bool(previous and previous == len(results)))
    if 0 < previous < len(results):
        meta["legacy"] = configuration(client, legacy=True)
    return results, {**meta, "processed": len(results), "pending": len(missing),
                     "legacy_records": previous, "validator": "menu-v3"}


def omissions(body, result):
    covered = {line for fact, _, _ in result.effects for line in fact.lines}
    covered.update(n["line"] for n in result.context if n["context_only"])
    return [i for i, (a, b) in enumerate(sentences(body), 1)
            if i not in covered and choices(body[a:b])
            and re.search(r"\d|DMG|grants?|deals?|increases?|reduces?|no longer", body[a:b], re.I)]


def extract_one(client, record, title, body, refresh=False, single_pass=False):
    path = cache_file(client, record, title, body)
    if path.exists() and not refresh:
        return read_cache(path, body), True
    prompt = prompt_for(title, body)
    candidates = []
    for _ in range(1 if single_pass else 2):
        answer = client.complete(prompt, output_schema(body))
        result = validate_answer(body, answer)
        missing = omissions(body, result)
        candidates.append((result, answer, missing))
        issues = [reason for _, _, reason in result.review if reason != "Kalimat belum terpetakan"]
        if missing:
            issues.append(f"Recheck possible mechanics on lines {missing}. Use only supported menu items")
        if not result.effects and choices(body):
            issues.append("No effects accepted. Check the menu against the source again")
        if not issues:
            break
        prompt += (
            "\nCorrection: " + " | ".join(dict.fromkeys(issues)) + ". "
            "Use only listed choices supported by the cited lines. "
            "Omit cooldown unless that line specifies a cooldown. Omit value unless it is "
            "a number or percentage. Do not turn flavor text into effects. "
            "Include every direct damage and state change. Return only corrected JSON."
        )
    result, answer, missing = min(candidates, key=lambda pair: (
        not pair[0].effects, len(pair[2]), len(pair[0].review), -len(pair[0].effects)))
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"key": path.stem, "record_id": record.id, **configuration(client),
            "checksum": fingerprint(answer), "answer": answer}
    with TemporaryDirectory(dir=path.parent) as temp:
        tmp = Path(temp) / path.name
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    return result, False


def extract(snapshot, record_ids=None, refresh=False, preview=False, single_pass=False):
    client = ChatClient.for_effects()
    rows = [(r, title, body) for r, title, body in descriptions(read_snapshot(snapshot))
            if not isinstance(r, Character)]
    requested = set(record_ids or ())
    if unknown := requested - {r.id for r, _, _ in rows}:
        raise ValueError(f"ID ekstraksi tidak dikenal: {sorted(unknown)}")
    if requested:
        rows = [row for row in rows if row[0].id in requested]
    if preview:
        if not requested:
            raise ValueError("Gunakan --record untuk memilih entri pratinjau")
        for record, title, body in rows:
            print(record.id, prompt_for(title, body), sep="\n")
        return {}
    counts = {"cached": 0, "extracted": 0, "effects": 0, "needs_review": 0}
    for i, (record, title, body) in enumerate(rows, 1):
        result, cached = extract_one(client, record, title, body, refresh, single_pass)
        counts["cached" if cached else "extracted"] += 1
        counts["effects"] += len(result.effects)
        counts["needs_review"] += len(result.review)
        if not cached:
            print(f"{i}/{len(rows)} {record.id}: {len(result.effects)} efek, "
                  f"{len(result.review)} tinjauan", flush=True)
    return counts
