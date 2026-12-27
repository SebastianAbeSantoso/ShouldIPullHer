"""Shows how Qwen4 35B turns a game text into graph facts. For the presentation, v19's data stays as it is.

    NVIDIA_API_KEY=... python demo_35b.py                       reads three texts live
    python demo_35b.py --saved                                  the same three from the saved replies of Dec 24, no key, no internet
    NVIDIA_API_KEY=... python demo_35b.py argos.skill rex.psyche.5   other texts, by id

If the live call fails, the saved reply is shown and the screen says so. New replies go to demo-35b/live/, never to inputs/.
The key is read from the environment and is never printed or saved."""
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import readings

DEFAULT = ("susan.psyche.3", "gratia.ultimate", "morgane.ultimate")
WAIT = 45


def live(saved, key, title, text):
    """One reply from NVIDIA with the settings of Dec 24. None and a reason if it doesn't come."""
    import requests
    import extract
    url, _, extra = extract.HOSTS[readings.SECOND]
    body = dict(model=saved["model"], temperature=saved["temperature"], max_tokens=4096, stream=False, seed=17, **extra,
                messages=[dict(role="system", content=saved["prompt"] + "\nReturn only JSON that matches this schema: " + json.dumps(saved["schema"])),
                          dict(role="user", content=f"{title}\n\n{text}")],
                response_format=dict(type="json_schema", json_schema=dict(name="effects", schema=saved["schema"])))
    try:
        reply = requests.post(url + "/chat/completions", json=body, headers={"Authorization": f"Bearer {key}"}, timeout=(10, WAIT), allow_redirects=False)
        if reply.status_code != 200:
            return None, f"HTTP {reply.status_code}"
        raw = (reply.json()["choices"][0]["message"].get("content") or "").rsplit("</think>", 1)[-1].strip()
        readings.parse(raw, text)
        return raw, ""
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError, AttributeError) as e:
        return None, type(e).__name__


def line(e):
    what = " ".join(x for x in (e["element"].strip(), e["changes"]) if x)
    return f"{e['receiver']}: {what} {e['direction']} {e['amount']}".rstrip() + (f", {e['duration']}" if e["duration"].strip() else "")


def main():
    ids = [a for a in sys.argv[1:] if not a.startswith("-")] or list(DEFAULT)
    load = lambda p: json.loads((HERE / p).read_text("utf8"))
    saved = load(f"inputs/extraction/{readings.SECOND}.json")
    tables = {n: [json.loads(l) for l in (HERE / "inputs/base/2026-12-19" / f"{n}.jsonl").read_text("utf8").splitlines()] for n in ("characters", "skills", "psyche", "motives")}
    texts = {r: (title, text) for r, title, text, _ in readings.descriptions(tables)}
    unknown = [i for i in ids if i not in texts]
    if unknown:
        raise SystemExit(f"No text with the id {unknown}. Ids look like {', '.join(DEFAULT)}.")
    first = load(f"inputs/extraction/{readings.BASE}.json")["records"]
    chosen = {e["record"]: e for e in load("inputs/overrides.json")["texts"]}
    key = "" if "--saved" in sys.argv else os.environ.get("NVIDIA_API_KEY", "").strip()
    print(f"Reader: {saved['model']}, temperature {saved['temperature']}, " + ("live through NVIDIA" if key else "saved replies of Dec 24") + "\n")
    for rid in ids:
        title, text = texts[rid]
        raw, why, start = None, "", time.time()
        if key:
            raw, why = live(saved, key, title, text)
        took, fresh = time.time() - start, raw is not None
        raw = raw or saved["records"][rid]["raw"][-1]
        effects = readings.parse(raw, text)
        print("=" * 88 + f"\n{title}   [{rid}]\n\nTEXT\n  {readings.flat(text)}\n\nJSON FROM THE MODEL ({f'live, {took:.1f} s' if fresh else 'saved' + (f', the live call failed: {why}' if why else '')})")
        print("  " + json.dumps(json.loads(raw[raw.index('{'):raw.rindex('}') + 1]), ensure_ascii=False, indent=1).replace("\n", "\n  "))
        print("\nCHECK BY CODE: are the quotes and numbers in the text?")
        for e in effects:
            print(f"  {'NO, ' + ', '.join(e['problems']) if e['problems'] else 'yes'} | {line(e)}")
        if not effects:
            print("  no effects")
        others = lambda x: [line(e) for e in readings.for_others(x)] or ["nothing for others"]
        entry = chosen.get(rid)
        used = readings.settle(first[rid]["effects"], saved["records"][rid]["effects"], entry) if entry else first[rid]["effects"]
        print(f"\nWHAT V19 USES (" + ("the two models differ here, Claude chose" if entry else "both models agree here") + ")\n  " + "\n  ".join(others(used)))
        same = not readings.differ(effects, used)
        print(f"  {'The same as' if same else 'DIFFERENT from'} this reading, in what others receive\n")
        if fresh:
            out = HERE / "demo-35b" / "live"
            out.mkdir(parents=True, exist_ok=True)
            now = datetime.now(timezone.utc)
            (out / f"{rid}-{now:%Y%m%d-%H%M%S}.json").write_text(json.dumps(dict(model=saved["model"], date=now.isoformat(timespec="seconds"), raw=raw), ensure_ascii=False, indent=1), "utf8")


if __name__ == "__main__":
    main()
