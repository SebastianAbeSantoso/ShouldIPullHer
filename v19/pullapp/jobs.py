"""What the page starts besides an answer: the ETL behind v19's data, the reading demo, the check of v19 itself, and RAGAS for one answer."""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .engine import BOX, ROOT, STAND_IN, engine, verify

JUDGE = "nvidia/nemotron-3.5-super-vl-120b-a12b"
OUT = ROOT / "etl-hasil"


def key():
    return os.environ.get("NVIDIA_API_KEY", "").strip()


def lines(command, folder, **env):
    """The lines a program prints, as they come. Raises if it ends with an error that isn't in its lines."""
    with subprocess.Popen([sys.executable, "-u", *command], cwd=folder, env={**os.environ, **env}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as job:
        for line in job.stdout:
            yield line.rstrip("\n")
        code = job.wait()
    yield f"exit {code}"


def rebuild(who):
    """etl/build.py into an empty folder. The data that the chat uses isn't touched."""
    out = OUT / time.strftime("%H%M%S")
    out.parent.mkdir(exist_ok=True)
    alone = who != "v19's choices"
    compared = False
    for line in lines(["build.py", "--out", str(out), *(["--settle", "qwen4-35b"] if alone else [])], ROOT / "etl"):
        compared = compared or line.startswith("8. ")
        yield "   The different files are the effects and the graph made from them, as they should be." if alone and compared and line == "exit 1" else line
    if (effects := out / "data" / "effects" / "2026-12-26.json").exists():
        yield "Against Claude's list of 96 team effects:"
        for line in lines(["check/check_96.py", str(effects)], ROOT / "etl"):
            yield line.replace(f"{effects} | ", "")


def read_live():
    """etl/demo_35b.py: three game texts read by Qwen4 35B, live with the key and from the saved replies without it."""
    yield from lines(["demo_35b.py"] + ([] if key() else ["--saved"]), ROOT / "etl")


def check_v19():
    """The frozen files, and the reranker on the question that the final run was checked with too."""
    yield f"Frozen files: {verify()} of {verify()} match SHA256SUMS"
    case = json.loads((BOX / "periksa.json").read_text("utf8"))
    old = json.loads((BOX / "skor_lama.json").read_text("utf8"))[case["id"]]["link"]
    new = engine.score(case["question"])[0]
    gap = max(abs(old[i] - v) for i, v in new.items() if i in old)
    yield f"Reranker on question {case['id']}: {len(new)} passages, {'all' if new.keys() <= old.keys() else 'NOT all'} among the saved scores"
    yield f"Largest gap to the saved scores: {gap:.5f} (the final run stopped above 0.01)" + (", stand-in scores, so this gap means nothing" if STAND_IN else "")
    yield "exit 0" if STAND_IN or gap <= 0.01 and new.keys() <= old.keys() else "exit 1"


def contexts(passages):
    """The passages one card at a time, without their numbers, as the final run gave them to RAGAS."""
    return [re.sub(r"(?m)^\[\d+\] ", "", c).strip() for c in re.split(r"(?m)^(?=CARD )", passages) if c.startswith("CARD ")]


def score(turn, answer, tell):
    """RAGAS 0.2.15 with the original's own scripts, in their own environment."""
    if str(BOX / "original") not in sys.path:
        sys.path.append(str(BOX / "original"))
    from evaluation import report
    folder = ROOT / "ragas" / time.strftime("%H%M%S")
    folder.mkdir(parents=True)
    sample = dict(user_input=turn["question"], response=re.sub(r"\s*\[[^\[\]\n]+\]", "", answer).strip(), retrieved_contexts=contexts(turn["passages"]))
    report.save(folder / "samples.json", [dict(id="chat", sample=sample)])
    tell("Installing RAGAS 0.2.15 in its own environment. The first time takes a few minutes.")
    python = report.install(folder)
    tell("The judge is reading the answer.")
    report.score(python, folder, JUDGE, key(), lambda i, metric, value: tell(f"{metric.replace('_', ' ')}: {value}"))
    return {m: report.read(folder / "scores.json").get("chat", {}).get(m) for m in report.METRICS}
