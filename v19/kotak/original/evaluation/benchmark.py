import csv
import json
import random
import re
import subprocess
import time

import requests

from app import index, runtime
from app.activity import emit
from app.answer import Conversation
from app.llm import ChatClient
from app.planner import Planner
from app.retrieval import render
from evaluation import report

SNAPSHOT = "2026-12-22"
JUDGE = "nvidia/nemotron-3.5-super-vl-120b-a12b"
BUDGET = 2048
SEED, TEMPERATURE, MAX_TOKENS = 17, 0.2, 2048
PORTS = {"gemma": 19875, "qwen": 19876, "qwen8": 19876}
QWEN_Q4 = (
    "Qwen3.5-9B-Q4_K_M.gguf",
    "unsloth/Qwen3.5-9B-GGUF",
    "3885219b6810b007914f3a7950a8d1b469d598a5",
    "03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8",
)
CONDITIONS = {
    "A": ("plain", "gemma"),
    "B": ("plain", "qwen"),
    "C": ("gemma", "gemma"),
    "D": ("qwen", "qwen"),
    "E": ("gemma", "qwen"),
    "F": ("gemma", "qwen8"),
}


class Seeded:

    def __init__(self, client):
        self.url, self.model, self.tokens = client.url, client.model, None

    def complete(self, prompt, *, system=None, max_tokens=MAX_TOKENS):
        messages = [{"role": "system", "content": system}] if system else []
        messages.append({"role": "user", "content": prompt})
        response = requests.post(
            self.url + "/chat/completions",
            json=dict(model=self.model, messages=messages, temperature=TEMPERATURE,
                      seed=SEED, max_tokens=max_tokens, stream=False),
            timeout=(10, 600),
        )
        response.raise_for_status()
        body = response.json()
        self.tokens = body.get("usage", {}).get("completion_tokens")
        choice = body["choices"][0]
        answer = choice["message"]["content"]
        if not answer or not answer.strip() or choice.get("finish_reason") == "length":
            raise ValueError("Empty or truncated model output")
        return answer


def strip_ids(text):
    return re.sub(r"\s*\[[^\[\]\n]+\]", "", text).strip()


def turns_of(case):
    return [q for q in (case["question"], case.get("follow_up")) if q]


def plain_prepare(active, encoder, question, previous):
    query = f"{previous} {question}".strip()

    def count(items):
        return len(encoder.tokenizer.encode(render(items), add_special_tokens=False).ids)

    chosen = []
    for _, item in active.search(encoder, query, len(active.evidence)):
        if count(chosen + [item]) <= BUDGET:
            chosen.append(item)
    return dict(
        question=question, effective_question=question, previous_topic=previous,
        retrieval_query=query, psyche={}, pull=False, support_only=False, trace=[],
        sources={e.id: e.source for e in chosen}, context=render(chosen),
        retrieved_contexts=[f"{e.title}\n{e.text}" for e in chosen], tokens=count(chosen),
    )


def prepare(out, name, cases, active, encoder, weights):
    path = out / f"evidence-{name}.json"
    saved = report.read(path)
    if all(c["id"] in saved for c in cases):
        return saved
    chat = None
    if name != "plain":
        runtime.stop_models()
        client = runtime.start_model(weights[name], PORTS[name])
        chat = Conversation(active, encoder, SNAPSHOT, BUDGET, Planner(client))
    for case in cases:
        if case["id"] in saved:
            continue
        if chat:
            chat.reset()
        turns, previous = [], ""
        for question in turns_of(case):
            emit("Retrieve", f"{name} · {case['id']}")
            start = time.monotonic()
            try:
                info = chat.prepare(question) if chat else plain_prepare(active, encoder, question, previous)
            except ValueError as exc:
                info = dict(question=question, status="failed", error=str(exc))
            info["prepare_seconds"] = time.monotonic() - start
            turns.append(info)
            previous = question
        saved[case["id"]] = turns
        report.save(path, saved)
    return saved


def answer(out, condition, cases, evidence, active, encoder, client):
    path = out / f"answers-{condition}.json"
    saved = report.read(path)
    chat = Conversation(active, encoder, SNAPSHOT, BUDGET, client=client)
    for case in cases:
        if case["id"] in saved:
            continue
        results = []
        for planned in evidence[case["id"]]:
            turn = json.loads(json.dumps(planned))
            client.tokens = None
            start = time.monotonic()
            if not turn.get("clarification") and turn.get("status") != "failed":
                emit("Answer", f"{condition} · {case['id']}")
                try:
                    chat.generate(turn, evaluate=True, max_tokens=MAX_TOKENS)
                except ValueError as exc:
                    turn.update(status="failed", error=str(exc))
            turn["generate_seconds"] = time.monotonic() - start
            turn["completion_tokens"] = client.tokens
            results.append(turn)
        saved[case["id"]] = results
        report.save(path, saved)


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def export(out, cases):
    answers = {name: report.read(out / f"answers-{name}.json") for name in CONDITIONS}
    pairs = [(name, case) for name in CONDITIONS for case in cases]
    random.Random(7).shuffle(pairs)
    blind, key = [], []
    for number, (name, case) in enumerate(pairs, 1):
        turns = answers[name][case["id"]]
        last = turns[-1]
        row_id = f"R{number:03d}"
        shown = [strip_ids(t.get("answer", "")) or "(no answer)" for t in turns]
        blind.append(dict(
            row=row_id, case=case["id"], question=" || ".join(turns_of(case)),
            reference_or_rubric=case.get("reference", case.get("rubric")),
            answer=" || ".join(shown), passed="", reason="",
        ))
        source, generator = CONDITIONS[name]
        key.append(dict(
            row=row_id, condition=name, evidence=source, generator=generator,
            route=last.get("plan", {}).get("intent", ""),
            citation_status=last.get("citation_status", ""),
            error=" | ".join(t.get("error", "") for t in turns if t.get("error")),
            passages=len(last.get("sources", {})), tokens=last.get("tokens", ""),
            completion_tokens=last.get("completion_tokens", ""),
            retrieved_ids=" ".join(last.get("sources", {})),
            seconds=round(sum(t.get("prepare_seconds", 0) + t.get("generate_seconds", 0) for t in turns), 1),
        ))
    write_csv(out / "blind.csv", blind)
    write_csv(out / "key.csv", key)


def ragas(out, cases, judge_key):
    summary = []
    for name in CONDITIONS:
        answers = report.read(out / f"answers-{name}.json")
        folder = out / f"ragas-{name}"
        folder.mkdir(exist_ok=True)
        samples = []
        for case in cases:
            if case["group"] == "manual":
                continue
            last = answers[case["id"]][-1]
            if not last.get("answer"):
                continue
            samples.append(dict(id=case["id"], sample=dict(
                user_input=case["question"], response=strip_ids(last["answer"]),
                retrieved_contexts=last["retrieved_contexts"])))
        report.save(folder / "samples.json", samples)
        python = report.install(folder)
        report.score(python, folder, JUDGE, judge_key, lambda k, m, v: print(name, k, m, v, flush=True))
        scores = report.read(folder / "scores.json")
        for metric in report.METRICS:
            values = [scores.get(s["id"], {}).get(metric) for s in samples]
            values = [float(v) for v in values if v is not None and str(v).lower() != "nan"]
            summary.append(dict(
                condition=name, metric=metric,
                mean=round(sum(values) / len(values), 4) if values else "",
                scored=len(values), samples=len(samples)))
        write_csv(out / "ragas-summary.csv", summary)


def main(judge_key="", extra_questions=None):
    dataset = report.read(report.ROOT / "evaluation" / "questions.json")
    cases = dataset["cases"]
    if extra_questions:
        cases = cases + json.loads(open(extra_questions, encoding="utf8").read())["cases"]
    if len({c["id"] for c in cases}) != len(cases):
        raise ValueError("Duplicate question ID")
    out = report.ROOT / "results-benchmark-q4"
    out.mkdir(exist_ok=True)

    index.build(SNAPSHOT)
    active = index.load(SNAPSHOT)
    encoder = index.MiniLM(offline=True)
    gemma_path, qwen8_path = runtime.prepare_models()
    weights = {"gemma": gemma_path, "qwen": runtime.download(*QWEN_Q4), "qwen8": qwen8_path}
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=report.ROOT,
                            capture_output=True, text=True).stdout.strip()
    report.save(out / "run.json", dict(
        commit=commit, snapshot=SNAPSHOT, budget=BUDGET, seed=SEED, temperature=TEMPERATURE,
        max_tokens=MAX_TOKENS, models={k: v.name for k, v in weights.items()},
        judge=JUDGE, cases=[c["id"] for c in cases]))

    try:
        evidence = {name: prepare(out, name, cases, active, encoder, weights)
                    for name in ("plain", "gemma", "qwen")}
        for generator in ("qwen", "qwen8", "gemma"):
            runtime.stop_models()
            client = Seeded(runtime.start_model(weights[generator], PORTS[generator]))
            for name, (source, used) in CONDITIONS.items():
                if used == generator:
                    answer(out, name, cases, evidence[source], active, encoder, client)
    finally:
        runtime.stop_models()

    export(out, cases)
    if judge_key.strip():
        ragas(out, cases, judge_key)
    archive = out.parent / "results-benchmark-q4.zip"
    subprocess.run(["zip", "-qr", str(archive), out.name, "-x", "*ragas-0215*"], cwd=out.parent, check=True)
    print("Done:", archive)


if __name__ == "__main__":
    import os

    main(os.environ.get("NVIDIA_API_KEY", ""))
