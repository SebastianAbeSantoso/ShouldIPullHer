"""Optional. Fetches the source pages again, keeps the HTML, and compares what it says with the saved base snapshot.

    python fetch_pages.py                    saves the pages in pages/<today>/ and compares
    python fetch_pages.py --saved pages/...  reads saved pages again, without the internet

It never changes inputs/. The site can change, so other text here is expected and is listed."""
import argparse
import json
import sys
from datetime import date
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE / "code")]
from app import ingest

parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument("--saved", type=Path)
a = parser.parse_args()
folder = a.saved or HERE / "pages" / date.today().isoformat()
sums = folder / "SHA256SUMS"
hashes = lambda: "".join(f"{sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in sorted(folder.glob("*.html")))
if sums.exists() and sums.read_text() != hashes():
    raise SystemExit(f"The pages in {folder} differ from their SHA256SUMS.")
new = ingest.collect(folder, offline=bool(a.saved))
sums.write_text(hashes())
print(f"{len(list(folder.glob('*.html')))} pages in {folder}")

old = {n: [json.loads(l) for l in (HERE / "inputs/base/2026-12-19" / f"{n}.jsonl").read_text("utf8").splitlines()] for n in new}
same = True
for name, records in new.items():
    now, then = {r.id: r.model_dump(mode="json") for r in records}, {r["id"]: r for r in old[name]}
    changed = [i for i in then if i in now and now[i] != then[i]]
    order = list(now) == list(then)
    same = same and order and not changed and now.keys() == then.keys()
    print(f"{name}: {len(now)} now, {len(then)} saved, new {sorted(now.keys() - then.keys())}, gone {sorted(then.keys() - now.keys())}, changed {changed}, order {'the same' if order else 'different'}")
print("The pages still give the saved base snapshot." if same else "The site says something else than the saved base snapshot. inputs/ is unchanged.")
