import json
import time
from datetime import date
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
import requests
from lxml import html
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .sources import characters, motives, psyche, skills
from .sources.common import check_count
from .schema import Character, Motive, Psyche, Skill

ROOT = Path(__file__).resolve().parents[1]
MODELS = {"characters": Character, "skills": Skill, "psyche": Psyche, "motives": Motive}


def version_name(snapshot):
    version = snapshot or date.today().isoformat()
    if date.fromisoformat(version).isoformat() != version:
        raise ValueError("Gunakan YYYY-MM-DD")
    return version


def read_snapshot(snapshot):
    folder = ROOT / "data" / version_name(snapshot)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if manifest["schema"] != 1 or manifest["snapshot"] != folder.name:
        raise ValueError("Versi data atau skema tidak cocok")
    tables = {}
    for name, model in MODELS.items():
        raw = (folder / f"{name}.jsonl").read_bytes()
        info = manifest["catalogs"][name]
        if sha256(raw).hexdigest() != info["sha256"]:
            raise ValueError(f"Isi {name} berbeda dari manifest")
        records = [model.model_validate_json(line) for line in raw.splitlines()]
        if len(records) != info["count"]:
            raise ValueError(f"Jumlah {name} berbeda dari manifest")
        tables[name] = records
    validate(tables)
    return tables


def validate(tables):
    frames = {}
    for name, records in tables.items():
        if not records:
            raise ValueError(f"Katalog {name} kosong")
        frame = pd.DataFrame([item.model_dump() for item in records])
        duplicates = frame.loc[frame.id.duplicated(), "id"].tolist()
        if duplicates:
            raise ValueError(f"ID ganda dalam {name}: {duplicates}")
        frames[name] = frame

    owners = frames["characters"][["id"]].rename(columns={"id": "character_id"})
    for name in ("skills", "psyche"):
        joined = frames[name].merge(owners, how="outer", validate="many_to_one", indicator=True)
        missing = joined.loc[joined["_merge"] != "both", "character_id"].unique()
        if len(missing):
            raise ValueError(f"Relasi {name} tidak lengkap: {missing.tolist()}")

    for owner, levels in frames["psyche"].groupby("character_id")["level"]:
        if sorted(levels) != list(range(1, 7)):
            raise ValueError(f"Psyche {owner} harus memuat 01 sampai 06")

    for owner, kinds in frames["skills"].groupby("character_id")["kind"]:
        if set(kinds) != set(skills.KINDS):
            raise ValueError(f"Kemampuan {owner} tidak lengkap")

    unknown = set(frames["motives"].character_class) - set(frames["characters"].character_class)
    if unknown:
        raise ValueError(f"Kelas Motive tidak dikenali: {sorted(unknown)}")


def collect(cache, offline=False):
    cache.mkdir(exist_ok=True, parents=True)
    with requests.Session() as session:
        retry = Retry(total=2, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])
        session.mount("https://", HTTPAdapter(max_retries=retry))

        def load(name, url):
            path = cache / f"{name}.html"
            if not path.exists():
                if offline:
                    raise FileNotFoundError(f"Cache belum tersedia: {path}")
                time.sleep(1)
                response = session.get(url, timeout=45)
                response.raise_for_status()
                if b"entity-lead" not in response.content and b"data-db-count" not in response.content:
                    raise ValueError(f"Halaman tidak dikenali: {url}")
                temp = path.with_suffix(".tmp")
                temp.write_bytes(response.content)
                temp.replace(path)
            return html.fromstring(path.read_text(encoding="utf-8"))

        page = load("skills", skills.URL)
        tables = {
            "skills": check_count(page, list(skills.parse(page))),
            "characters": list(characters.parse(page, load)),
        }
        for name, source in (("psyche", psyche), ("motives", motives)):
            page = load(name, source.URL)
            tables[name] = check_count(page, list(source.parse(page)))
    validate(tables)
    return tables


def publish(tables, destination):
    destination.parent.mkdir(exist_ok=True, parents=True)
    manifest = {"snapshot": destination.name, "schema": 1, "catalogs": {}}
    with TemporaryDirectory(dir=destination.parent) as temp:
        folder = Path(temp) / "snapshot"
        folder.mkdir()
        for name, records in tables.items():
            raw = "".join(record.model_dump_json() + "\n" for record in records).encode()
            (folder / f"{name}.jsonl").write_bytes(raw)
            manifest["catalogs"][name] = {"count": len(records), "sha256": sha256(raw).hexdigest()}
        (folder / "manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
        if destination.exists():
            for file in folder.iterdir():
                old = destination / file.name
                if not old.is_file() or old.read_bytes() != file.read_bytes():
                    raise FileExistsError(f"Versi {destination.name} berbeda. Gunakan versi baru.")
        else:
            folder.rename(destination)


def fetch(snapshot=None, offline=False):
    version = version_name(snapshot)
    tables = collect(ROOT / "refresh" / version, offline)
    publish(tables, ROOT / "data" / version)
    return {name: len(records) for name, records in tables.items()}
