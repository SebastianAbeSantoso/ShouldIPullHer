"""Optional. Asks a model to read the texts. Costs money or quota and never gives exactly the same replies.

    OPENROUTER_API_KEY=... python extract.py qwen3.5-9b      all 291 texts again
    NVIDIA_API_KEY=...     python extract.py qwen4-35b       all 291 texts again
    OPENROUTER_API_KEY=... python extract.py nemotron-120b   the 28 texts where those two differ, for the vote (RULE_120B.md)

The replies go to new-extraction/, never to inputs/. The key is read from the environment and is never printed or saved."""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import readings

ROUTER, STOP, FLOOR = "https://openrouter.ai/api/v1", 0.05, 0.25
HOSTS = {
    "qwen3.5-9b": (ROUTER, "OPENROUTER_API_KEY", dict(top_p=0.95, reasoning=dict(enabled=False), provider=dict(require_parameters=True, order=["primeintellect"], allow_fallbacks=False))),
    "qwen4-35b": ("https://integrate.api.nvidia.com/v1", "NVIDIA_API_KEY", dict(top_p=0.95, chat_template_kwargs=dict(enable_thinking=False))),
    "nemotron-120b": (ROUTER, "OPENROUTER_API_KEY", dict(top_p=0.95, reasoning=dict(enabled=False), provider=dict(require_parameters=True))),
}
IDS = {"nemotron-120b": "nvidia/nemotron-3-super-120b-a12b"}
SHAPES = ("json_schema", "json_object", "")
SEEDS = (17, 43)
GAP = 1.6


class Refused(Exception):
    pass


def balance(url, key):
    reply = requests.get(url + "/credits", headers={"Authorization": f"Bearer {key}"}, timeout=30, allow_redirects=False)
    if reply.status_code != 200:
        raise SystemExit("The account's balance can't be read, so nothing was started.")
    data = reply.json()["data"]
    return data["total_credits"] - data["total_usage"]


def ask(url, key, body):
    """One reply: its text, whether it was cut off, the cost, the host and the model that answered."""
    for attempt in range(6):
        time.sleep(GAP * (1 if not attempt else 2 ** attempt))
        try:
            reply = requests.post(url + "/chat/completions", json=body, headers={"Authorization": f"Bearer {key}"}, timeout=(10, 300), allow_redirects=False)
        except (requests.Timeout, requests.ConnectionError):
            continue
        data = reply.json() if reply.status_code == 200 else {}
        if data.get("choices"):
            choice = data["choices"][0]
            text = (choice["message"].get("content") or "").rsplit("</think>", 1)[-1].strip()
            return text, choice.get("finish_reason") == "length", float((data.get("usage") or {}).get("cost") or 0), data.get("provider"), data.get("model")
        if reply.status_code in (400, 404, 422):
            raise Refused(reply.status_code)
        if reply.status_code not in (200, 408, 429, 500, 502, 503, 504):
            raise SystemExit(f"The host refused the request (HTTP {reply.status_code}).")
    raise SystemExit("No answer from the host. Run the command again, finished texts are kept.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("model", choices=HOSTS)
    parser.add_argument("--url", help="another host with the same API")
    parser.add_argument("--out", type=Path, default=HERE / "new-extraction")
    a = parser.parse_args()
    url, name, extra = HOSTS[a.model]
    url, router = a.url or url, url == ROUTER
    key = os.environ.get(name, "").strip()
    if not key:
        raise SystemExit(f"Set {name} first.")
    load = lambda n: json.loads((HERE / "inputs/extraction" / f"{n}.json").read_text("utf8"))
    third = a.model == readings.THIRD
    saved = load(readings.SECOND if third else a.model)
    tables = {n: [json.loads(l) for l in (HERE / "inputs/base/2026-12-19" / f"{n}.jsonl").read_text("utf8").splitlines()] for n in ("characters", "skills", "psyche", "motives")}
    texts = list(readings.descriptions(tables))
    if third:
        one, two = (load(n)["records"] for n in (readings.BASE, readings.SECOND))
        texts = [t for t in texts if readings.differ(one[t[0]]["effects"], two[t[0]]["effects"])]
    path = a.out / f"{a.model}.json"
    new = json.loads(path.read_text("utf8")) if path.exists() else {
        **{k: saved[k] for k in ("prompt", "schema", "catalog", "catalog_sha256", "temperature")}, "model": IDS.get(a.model, saved["model"]),
        "date": datetime.now(timezone.utc).isoformat(timespec="seconds"), "extra": extra, "seeds": SEEDS, "format": SHAPES[0], "hosts": {}, "served": [], "spent_usd": 0.0, "records": {}}
    system = saved["prompt"] + "\nReturn only JSON that matches this schema: " + json.dumps(saved["schema"])
    path.parent.mkdir(parents=True, exist_ok=True)
    if router:
        left = balance(url, key)
        if left < FLOOR + STOP:
            raise SystemExit(f"Only ${left:.2f} on the account. This needs ${FLOOR + STOP:.2f}, so nothing was started.")
    print(f"{new['model']}: {len(texts)} texts, {sum(t[0] in new['records'] for t in texts)} already read", flush=True)
    for number, (rid, title, text, needs) in enumerate(texts, 1):
        if rid in new["records"]:
            continue
        row = dict(title=title, needs=needs, raw=[])
        for seed in SEEDS:
            while True:
                if router and new["spent_usd"] >= STOP:
                    raise SystemExit(f"Stopped at ${new['spent_usd']:.3f}.")
                body = dict(model=new["model"], temperature=saved["temperature"], max_tokens=4096, stream=False, seed=seed, **extra,
                            messages=[dict(role="system", content=system), dict(role="user", content=f"{title}\n\n{text}")])
                if new["format"]:
                    body["response_format"] = dict(type="json_schema", json_schema=dict(name="effects", schema=saved["schema"])) if new["format"] == "json_schema" else dict(type="json_object")
                if router:
                    body["usage"] = dict(include=True)
                try:
                    reply, cut, cost, host, served = ask(url, key, body)
                    break
                except Refused as refused:
                    if new["format"] != SHAPES[-1]:
                        new["format"] = SHAPES[SHAPES.index(new["format"]) + 1]
                    elif extra.get("provider", {}).pop("require_parameters", None):
                        new["format"], new["extra"] = SHAPES[0], extra
                    else:
                        raise SystemExit(f"The host refused the request (HTTP {refused}).")
            row["raw"].append(reply)
            new["spent_usd"] = round(new["spent_usd"] + cost, 6)
            new["hosts"][str(host)] = new["hosts"].get(str(host), 0) + 1
            new["served"] = sorted({*new["served"], str(served)})
            try:
                if cut:
                    raise ValueError
                row["effects"] = readings.parse(reply, text)
                break
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
        new["records"][rid] = row
        path.write_text(json.dumps(new, ensure_ascii=False, indent=1), "utf8")
        if number % 25 == 0:
            print(f"{number} of {len(texts)}", flush=True)
    done = {r: v for r, v in new["records"].items() if "effects" in v}
    print(f"{len(done)} of {len(texts)} read, ${new['spent_usd']:.4f}, answer format {new['format'] or 'free'}, hosts {new['hosts']}. Saved in {path}")
    if not third:
        other = [r for r in done if readings.differ(done[r]["effects"], saved["records"][r]["effects"])]
        print(f"{len(other)} differ from the saved reading in what they give to others: {other}")


if __name__ == "__main__":
    main()
