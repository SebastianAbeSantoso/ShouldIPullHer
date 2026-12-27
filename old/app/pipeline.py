import csv
import json
import re
import shutil
import time
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from zipfile import ZIP_DEFLATED, ZipFile

import pandas as pd

from evaluation import report

from . import index, ingest, runtime
from .activity import case, emit
from .answer import Conversation
from .llm import ChatClient, NIM, nim_model_id
from .planner import Planner

SAVED = "2026-12-22"
LOCAL_MODELS = ("Local Gemma 4 E4B", "Local Qwen3.5-9B")
JUDGE = "nvidia/nemotron-3.5-super-vl-120b-a12b"
DATA = report.ROOT / "evaluation"


class ModelChoiceError(ValueError):
    pass


def evaluation_cases(dataset, mode):
    if mode not in ("full", "fact", "decision"):
        raise ValueError("Unknown evaluation set.")
    return [c for c in dataset["cases"] if mode == "full" or
            (c["group"] == "manual") == (mode == "decision")]


def graded_samples():
    contexts = report.read(DATA / "contexts.json")
    questions = {c["id"]: c["question"] for c in report.read(DATA / "questions.json")["cases"]}
    with (DATA / "results.csv").open(encoding="utf8", newline="") as f:
        answers = {
            r["case"]: re.sub(r"\s*\[\d+\]", "", r["answer"]).strip()
            for r in csv.DictReader(f)
            if r["model"] == "Qwen3.5-9B Q8_0"
            and r["group"] == "reference"
            and r["condition"] == "original"
            and r["seed"] == "17"
        }
    samples = [
        dict(id=k, sample=dict(user_input=questions[k], response=answers[k], retrieved_contexts=v))
        for k, v in contexts.items()
    ]
    frozen = json.dumps(samples, ensure_ascii=False, sort_keys=True).encode()
    if sha256(frozen).hexdigest() != "d7e40b28085bfbacf0f9fd5021aa85e8532004bf6ca681c83a9fdfd9e5545f05":
        raise ValueError("The saved inputs differ from the graded run.")
    return samples


class Pipeline:
    def __init__(self, revision, get_key):
        self.revision = revision
        self.get_key = get_key
        self.folder = ingest.ROOT / "results-presentation"
        self.folder.mkdir(exist_ok=True)
        self.snapshot = SAVED
        self.active = self.encoder = self.weights = None
        self.raw = self.prepared = self.latest = None

    def extract(self):
        emit("Extract", "Requesting the English catalog")
        cache = Path(mkdtemp(dir=self.folder))
        tables = ingest.collect(cache)
        path = cache / "extracted.json"
        ingest.export_tables(tables, path)
        self.raw, self.prepared = path, None
        emit("Extract", f"Validated {sum(map(len, tables.values()))} records")
        return path

    def transform(self):
        emit(
            "Transform",
            "Reading the last extraction" if self.raw else "Reading the saved base from 2026-12-19",
        )
        base = ingest.import_tables(self.raw) if self.raw else ingest.read_snapshot("2026-12-19")
        tables = ingest.transform(base)
        path = (self.raw.parent if self.raw else self.folder) / "catalog.json"
        ingest.export_tables(tables, path)
        self.prepared = path
        emit("Transform", f"Verified {len(tables['documents'])} supporting documents")
        return path

    def build(self, saved=False):
        version = SAVED
        if not saved:
            if not self.prepared:
                raise ValueError("Transform the records first.")
            version = "refresh-" + sha256(self.prepared.read_bytes()).hexdigest()[:16]
            tables = ingest.import_tables(self.prepared, transformed=True)
            ingest.publish(tables, ingest.ROOT / "data" / version)
        emit("Tokenize", f"Checking catalog {version}")
        stats = index.build(version)
        active = index.load(version)
        encoder = index.MiniLM(offline=True)
        path = self.folder / f"index-{version}.zip"
        with ZipFile(path, "w", ZIP_DEFLATED) as archive:
            for folder in ("data", "indexes"):
                for f in (ingest.ROOT / folder / version).iterdir():
                    if f.is_file():
                        archive.write(f, f.relative_to(ingest.ROOT))
        if version != self.snapshot:
            self.latest = None
        self.snapshot, self.active, self.encoder = version, active, encoder
        emit(
            "Index",
            f"{stats['records']} records · {stats['vectors']} vectors · {stats['edges']} graph edges",
        )
        return path

    def prepare(self):
        job = runtime.start_preparation()
        if not job.done():
            raise ModelChoiceError("Local models are preparing. Choose NIM for both roles or wait for preparation to finish.")
        if job.exception():
            raise ModelChoiceError("Local preparation failed. Retry Prepare models or use NIM for both roles.")
        if self.active is None:
            self.build(saved=True)
        self.weights = job.result()
        return self.weights

    def conversation(self, planner=LOCAL_MODELS[0], generator=LOCAL_MODELS[1]):
        choices = (planner, generator)
        remote = set(choices).difference(LOCAL_MODELS)
        if any(not name or not nim_model_id(name) for name in remote):
            raise ModelChoiceError("Choose a local model or enter a NIM model ID in provider/model format.")
        key = self.get_key() if remote else ""
        if remote and not key:
            raise ModelChoiceError("Enable NVIDIA_API_KEY in Colab Secrets and relaunch, or choose local models.")
        if any(name in LOCAL_MODELS for name in choices):
            self.prepare()
        elif self.active is None:
            self.build(saved=True)
        clients = {}
        for name in dict.fromkeys(choices):
            if name in remote:
                clients[name] = ChatClient(NIM, name, key)
            else:
                i = LOCAL_MODELS.index(name)
                clients[name] = runtime.LocalClient(self.weights[i], 19875 + i)
        return Conversation(self.active, self.encoder, self.snapshot, 2048,
                            Planner(clients[planner]), clients[generator])

    def evaluate(self, mode, number):
        dataset = report.read(DATA / "questions.json")
        cases = evaluation_cases(dataset, mode)
        planner, generator = self.prepare()
        for c in cases:
            for group in c.get("source_groups", []):
                if not set(group) <= self.active.parents.keys():
                    raise ValueError(f"Missing evidence for {c['id']}. Switch to the saved catalog.")
        out = self.folder / f"{self.snapshot}-{self.revision[:10]}-{mode}-{int(number)}"
        out.mkdir(exist_ok=True)
        plans = report.read(out / "plans.json")
        answers = report.read(out / "answers.json")
        self.latest = None
        runtime.stop_models()
        try:
            if len(plans) < len(cases):
                chat = Conversation(
                    self.active,
                    self.encoder,
                    self.snapshot,
                    2048,
                    Planner(runtime.start_model(planner, 19875)),
                )
                for i, c in enumerate(cases, 1):
                    key = c["id"]
                    if key in plans:
                        continue
                    case.set(f"{i}/{len(cases)} · {key} · ")
                    chat.reset()
                    turns = []
                    for q in [c["question"], c.get("follow_up")]:
                        if q:
                            emit("Plan", q)
                            start = time.monotonic()
                            t = chat.prepare(q)
                            t["seconds"] = time.monotonic() - start
                            turns.append(t)
                    plans[key] = turns
                    report.save(out / "plans.json", plans)
            case.set("")
            report.export_plans(out, plans)
            runtime.stop_models()
            if len(answers) < len(cases):
                chat = Conversation(
                    self.active,
                    self.encoder,
                    self.snapshot,
                    2048,
                    client=runtime.start_model(generator, 19876),
                )
                for i, (key, turns) in enumerate(plans.items(), 1):
                    if key in answers:
                        continue
                    case.set(f"{i}/{len(cases)} · {key} · ")
                    results = []
                    for plan in turns:
                        t = dict(plan)
                        if t.get("clarification"):
                            t["status"] = "clarification"
                        else:
                            start = time.monotonic()
                            try:
                                chat.generate(t, evaluate=True)
                                t.update(
                                    status="answered",
                                    response=re.sub(r"\s*\[[^\[\]\n]+\]", "", t["answer"]).strip(),
                                )
                            except ValueError as exc:
                                t.update(status="failed", error=str(exc))
                            t["seconds"] += time.monotonic() - start
                        results.append(t)
                    answers[key] = results
                    report.save(out / "answers.json", answers)
        finally:
            case.set("")
            runtime.stop_models()
        emit("Check", "Checking source coverage and exporting planner actions")
        samples, rows = report.collect(cases, answers, self.active)
        report.save(out / "samples.json", samples)
        report.save(
            out / "dataset.json",
            {
                **dataset,
                "cases": cases,
                "snapshot": self.snapshot,
                "reference_snapshot": dataset["snapshot"],
            },
        )
        report.save(
            out / "run.json",
            dict(
                snapshot=self.snapshot,
                source_commit=self.revision,
                mode=mode,
                run=number,
                planner=planner.stem,
                generator=generator.stem,
                budget=2048,
            ),
        )
        report.review(out, rows, None)
        self.latest = out
        emit("Check", f"{len(answers)} cases · {len(samples)} reference answers ready for scoring")
        return report.archive(out, out.name + ".zip", False)

    def score(self, graded, key, judge=JUDGE):
        if graded:
            out = self.folder / "graded-d7e40b28085b"
            out.mkdir(exist_ok=True)
            report.save(out / "samples.json", graded_samples())
        else:
            out = self.latest
            if not out:
                raise ValueError("Evaluate the active catalog first.")
        samples = report.read(out / "samples.json")
        if not samples:
            raise ValueError("No completed reference answers to score.")
        if not judge or not nim_model_id(judge):
            raise ValueError("Choose a NIM judge in provider/model format.")
        identity = sha256(judge.encode() + (out / "samples.json").read_bytes()).hexdigest()[:12]
        scored = self.folder / f"{out.name}-ragas-{identity}"
        scored.mkdir(exist_ok=True)
        for file in out.iterdir():
            if file.name in {"samples.json", "run.json", "dataset.json", "plans.json", "answers.json",
                             "summary.csv", "review.csv", "planner.csv", "actions.csv"}:
                shutil.copyfile(file, scored / file.name)
        self.score_samples(scored, samples, key, judge)
        return report.archive(scored, scored.name + ".zip")

    def score_chat(self, turn, judge=JUDGE):
        if not turn or turn.get("clarification") or not turn.get("retrieved_contexts"):
            raise ValueError("Ask a question with retrieved passages first.")
        key = self.get_key()
        if not key:
            raise ValueError("Set NVIDIA_API_KEY in Colab Secrets and grant notebook access.")
        sample = dict(
            user_input=turn["question"],
            response=re.sub(r"\s*\[[^\[\]\n]+\]", "", turn["answer"]).strip(),
            retrieved_contexts=turn["retrieved_contexts"],
        )
        with TemporaryDirectory(dir=self.folder) as folder:
            out = Path(folder)
            samples = [dict(id="chat", sample=sample)]
            report.save(out / "samples.json", samples)
            return self.score_samples(out, samples, key, judge).loc["chat"]

    def score_samples(self, out, samples, key, judge):
        if not judge or not nim_model_id(judge):
            raise ValueError("Choose a NIM judge in provider/model format.")
        emit("RAGAS", f"Preparing RAGAS 0.2.15 for {len(samples)} answer(s)")
        python = report.install(out)
        emit("RAGAS", f"Scoring with {judge}")
        report.score(python, out, judge, key, lambda k, m, v: emit("RAGAS", f"{k} · {m} = {v}"))
        scores = report.read(out / "scores.json")
        rows = []
        for item in samples:
            k = item["id"]
            n = len("\n".join(item["sample"]["retrieved_contexts"]))
            rows.append(
                dict(
                    id=k,
                    context_chars=n,
                    context_over_7000=n > 7000,
                    **{m: scores[k].get(m) for m in report.METRICS},
                )
            )
        df = pd.DataFrame(rows).set_index("id")
        values = (
            df[report.METRICS]
            .apply(pd.to_numeric, errors="coerce")
            .replace([float("inf"), -float("inf")], float("nan"))
        )
        if values.isna().any().any():
            raise ValueError(
                f"{int(values.isna().sum().sum())} scores missing. Check NVIDIA access and retry scoring."
            )
        df.to_csv(out / "ragas.csv")
        values.agg(["mean", "count"]).T.assign(missing=0).to_csv(out / "ragas-summary.csv")
        emit("RAGAS", " · ".join(f"{m.replace('_', ' ')} {v:.4f}" for m, v in values.mean().items()))
        return values
