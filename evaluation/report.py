import csv
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
METRICS = ["context_relevance", "faithfulness", "answer_relevancy"]


def save(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf8")
    tmp.replace(path)


def read(path):
    return json.loads(path.read_text("utf8")) if path.exists() else {}


def export_plans(out, plans):
    with (out / "planner.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "id",
                "turn",
                "question",
                "intent",
                "extraction",
                "state",
                "subject",
                "entities",
                "unknowns",
                "context",
            ]
        )
        for key, turns in plans.items():
            for turn, record in enumerate(turns, 1):
                plan = record.get("plan", {})
                writer.writerow(
                    [
                        key,
                        turn,
                        record["question"],
                        plan.get("intent", "clarification"),
                        plan.get("extraction_status", ""),
                        json.dumps(plan.get("player_state", {})),
                        json.dumps(plan.get("subject", {})),
                        json.dumps(plan.get("entities", [])),
                        json.dumps(plan.get("unknowns", [])),
                        json.dumps(record.get("decision_context", {})),
                    ]
                )
    with (out / "actions.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "id",
                "turn",
                "step",
                "action",
                "tokens_before",
                "tokens_after",
                "added",
                "displaced",
                "stop_reason",
                "search_targets",
                "evidence_notes",
                "objective_coverage",
                "objectives",
            ]
        )
        for key, turns in plans.items():
            for turn, plan in enumerate(turns, 1):
                trace = plan["trace"]
                reason = plan.get("planner_stop", "clarification")
                if not trace:
                    writer.writerow([key, turn, 0, "", 0, 0, "", "", reason, "[]", "[]", "", "[]"])
                for step, event in enumerate(trace, 1):
                    writer.writerow(
                        [
                            key,
                            turn,
                            step,
                            event["action"],
                            event["tokens_before"],
                            event["tokens"],
                            " ".join(event["added"]),
                            " ".join(event["displaced"]),
                            reason if step == len(trace) else "",
                            json.dumps(event["search_targets"], ensure_ascii=False),
                            json.dumps(event["evidence_notes"], ensure_ascii=False),
                            event["objective_coverage"],
                            json.dumps(event["objectives"], ensure_ascii=False),
                        ]
                    )


def collect(cases, answers, index):
    if not answers:
        raise ValueError("No saved answers. Run cells 5 and 6 before exporting results.")
    samples, rows = [], []
    for c in cases:
        key = c["id"]
        turns = answers.get(key, [dict(status="pending", seconds=0)])
        t = turns[-1]
        row = dict(
            id=key,
            group=c["group"],
            status=t["status"],
            question=c["question"],
            answer=t.get("answer", ""),
            error=t.get("error", ""),
            seconds=sum(a["seconds"] for a in turns),
            tokens=t.get("tokens"),
            turns=len(turns),
            first_answer=turns[0].get("answer", ""),
            follow_up=c.get("follow_up", ""),
            reference=c.get("reference", c.get("rubric")),
            citation_status=t.get("citation_status", ""),
            citation_error=t.get("citation_error", ""),
            searches=sum(
                bool(step.get("action")) and step["action"] != "stop" for step in t.get("trace", [])
            ),
            objective_coverage=t.get("objective_coverage"),
            objective_count=len(t.get("objectives", [])),
            review="",
            notes="",
        )
        row["intent"] = t.get("plan", {}).get("intent", "")
        row["planner_stop"] = ""
        rows.append(row)
        if t["status"] == "pending":
            row.update(source_coverage=None, cited_coverage=None)
            continue
        evidence = t.get("attempt", t)
        records = {k: index.evidence[k].record_id for k in evidence.get("sources", {})}
        row["retrieved_ids"] = " ".join(records)
        row["cited_ids"] = " ".join(t.get("citations", {}))
        row["planner_stop"] = evidence.get("planner_stop", "")
        if c["group"] == "manual":
            continue
        groups = c["source_groups"]
        retrieved = set(records.values())
        cited = {records[k] for k in t.get("citations", {})}
        row["source_coverage"] = sum(bool(retrieved.intersection(g)) for g in groups) / len(groups)
        row["cited_coverage"] = sum(bool(cited.intersection(g)) for g in groups) / len(groups)
        if t["status"] == "answered":
            contexts = t["retrieved_contexts"]
            row["context_over_7000"] = len("\n".join(contexts)) > 7000
            samples.append(
                dict(
                    id=key,
                    sample=dict(
                        user_input=c["question"], response=t["response"], retrieved_contexts=contexts
                    ),
                )
            )

    return samples, rows


def install(out):
    envdir = out.parent / "ragas-0215"
    python = envdir / "bin/python"
    if not python.exists():
        subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(envdir)], check=True)
    pip = [sys.executable, "-m", "pip", "--python", str(python)]
    subprocess.run(pip + ["install", "-q", "-r", ROOT / "evaluation/requirements.txt"], check=True)
    (out / "versions.txt").write_bytes(subprocess.check_output(pip + ["freeze"]))
    return python


def score(python, out, model, key, progress=None):
    if not key.strip():
        raise ValueError("A judge API key is required.")
    env = dict(
        os.environ,
        RAGAS_DO_NOT_TRACK="true",
        HF_HUB_DISABLE_TELEMETRY="1",
        LANGCHAIN_TRACING_V2="false",
        LANGSMITH_TRACING="false",
        PYTHONPATH=str(ROOT),
        JUDGE_KEY=key.strip(),
    )
    command = [python, "-u", ROOT / "evaluation/score.py", out, model]
    if progress is None:
        subprocess.run(command, env=env, cwd=ROOT, check=True)
        return
    with subprocess.Popen(command, env=env, cwd=ROOT, stdout=subprocess.PIPE, text=True) as process:
        for line in process.stdout:
            parts = line.split()
            if len(parts) >= 3 and parts[1] in METRICS:
                progress(parts[0], parts[1], parts[2])
        if process.wait():
            raise RuntimeError("RAGAS stopped. Check the notebook output and retry.")


def archive(out, name, include_scores=True):
    path = out.parent / name
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for file in sorted(out.iterdir()):
            if not include_scores and file.name in {
                "judge-model.txt",
                "scores.json",
                "judge.jsonl",
                "retries.jsonl",
                "versions.txt",
            }:
                continue
            if file.is_file() and file.suffix in {".csv", ".json", ".jsonl", ".txt"}:
                z.write(file, file.name)
    return path


def review(out, rows, judge):
    scores = {}
    if judge and (out / "judge-model.txt").exists() and (out / "judge-model.txt").read_text() == judge:
        scores = read(out / "scores.json")
    df = pd.DataFrame([{**r, **scores.get(r["id"], {})} for r in rows])
    metrics = METRICS if judge else []
    for name in metrics:
        df[name] = pd.to_numeric(df.get(name, float("nan")), errors="coerce")
    auto = df[df.group != "manual"]
    if auto.empty:
        summary = df.groupby(["group", "status"]).size().reset_index(name="count")
        summary.to_csv(out / "summary.csv", index=False)
        df.to_csv(out / "review.csv", index=False)
        return df, summary

    summary = []
    for group, block in [("all", auto), *auto.groupby("group")]:
        for name in metrics + ["source_coverage", "cited_coverage"]:
            vals = block[name].dropna()
            summary.append(
                dict(
                    group=group,
                    metric=name,
                    mean=vals.mean(),
                    valid=len(vals),
                    total=len(block),
                    missing=len(block) - len(vals),
                )
            )
    summary = pd.DataFrame(summary)

    summary.to_csv(out / "summary.csv", index=False)
    df.to_csv(out / "review.csv", index=False)
    return df, summary
