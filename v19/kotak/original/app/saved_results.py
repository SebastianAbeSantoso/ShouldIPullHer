from decimal import Decimal, ROUND_HALF_UP
from html import escape

import pandas as pd

from evaluation import report

from .pipeline import DATA


def details(label, lines):
    body = "".join(f"<p><b>{escape(key)}</b><br>{escape(value)}</p>" for key, value in lines)
    return f"<details><summary>{escape(label)}</summary>{body}</details>"


def table(columns, rows):
    header = "".join(f'<th scope="col">{name}</th>' for name in columns)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return (
        '<div class="results-grid" tabindex="0"><table>'
        f"<thead><tr>{header}</tr></thead><tbody>{body}</tbody></table></div>"
    )


def saved_results():
    questions = report.read(DATA / "questions.json")["cases"]
    results = pd.read_csv(DATA / "results.csv")
    original = results.loc[
        (results.model == "Qwen3.5-9B Q8_0") & (results.condition == "original")
    ].set_index(["case", "seed"], verify_integrity=True)
    scores = pd.read_csv(DATA / "ragas.csv", index_col="id")
    facts, decisions = [], []
    for case in questions:
        key = case["id"]
        question = case["question"]
        if "reference" in case:
            answer = original.loc[(key, 17)]
            values = scores.loc[key]
            evidence = f"{values.context_chars:,} characters"
            if values.context_over_7000:
                evidence += ". Context relevance used the first 7,000."
            info = details(question, [
                ("Reference", case["reference"]),
                ("Qwen answer", answer.answer),
                ("Manual review", answer.review),
                ("Retrieved context", evidence),
            ])
            facts.append([key, info, *(f"{values[m]:.4f}" for m in report.METRICS),
                          "Pass" if answer.passed else "Fail"])
        else:
            lines = []
            if case.get("follow_up"):
                lines.append(("Player clarification", case["follow_up"]))
            lines.append(("Rubric", case["rubric"]))
            grades = []
            for seed in (17, 43, 89):
                answer = original.loc[(key, seed)]
                grade = "Pass" if answer.passed else "Fail"
                grades.append(grade)
                lines.extend([
                    (f"Seed {seed} / {grade} / {answer.citation_status} citation IDs", answer.answer),
                    ("Manual review", answer.review),
                ])
            decisions.append([key, details(question, lines), *grades, f"{grades.count('Pass')}/3"])

    means = [Decimal(str(scores[m].mean())).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
             for m in report.METRICS]
    facts.append(["", "Mean / manual passes", *map(str, means),
                  f"{sum(row[-1] == 'Pass' for row in facts)}/{len(facts)}"])
    return (
        table(["ID", "Factual question", "Context relevance", "Faithfulness", "Answer relevancy", "Manual"], facts),
        table(["ID", "Decision question", "Seed 17", "Seed 43", "Seed 89", "Passed"], decisions),
    )
