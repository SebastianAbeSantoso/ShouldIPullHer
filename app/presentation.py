from concurrent.futures import ThreadPoolExecutor
from html import escape
from queue import Empty, Queue
from time import monotonic
from zipfile import ZipFile

import gradio as gr
import pandas as pd
import requests

from evaluation import report

from . import runtime
from .activity import emit, listener
from .demo import CSS, EXAMPLES, inspect_turn
from .llm import nim_models
from .pipeline import JUDGE, LOCAL_MODELS, SAVED, ModelChoiceError, Pipeline
from .saved_results import saved_results

CSS += """
.flow {display:flex; align-items:center; gap:5px; flex-wrap:wrap; margin-bottom:7px}
.flow span {border:1px solid #7d939980; border-radius:6px; padding:5px 11px; font-size:13px}
.flow .seen {background:#d7e9e6;color:#174944}
.flow .active {background:#244859;color:white;border-color:#244859;box-shadow:inset 0 -3px #dcba7a}
.flow .failed {background:#8c3030;color:white}
.live {padding:12px 16px;border:1px solid #7d939960;border-radius:10px}
.live small {opacity:.85;letter-spacing:.04em}
.results-grid {overflow:auto; font-size:14px; font-variant-numeric:tabular-nums}
.results-grid table {width:100%; min-width:760px; border-collapse:collapse}
.results-grid :is(th,td) {padding:10px; text-align:center; border-bottom:1px solid #81949b55}
.results-grid :is(th,td):nth-child(2) {text-align:left; width:49%}
.results-grid th {background:#78989d20}
.results-grid summary {cursor:pointer; font-weight:500}
.results-grid details[open] summary {font-weight:700}
.results-grid p {white-space:pre-wrap; overflow-wrap:anywhere; margin:12px 0}
.results-grid tr:has(details[open]) td {vertical-align:top; background:#78989d0d}
.execution-log {max-height:175px; font-size:13px; line-height:1.65}
"""

STAGES = (
    "Extract",
    "Transform",
    "Tokenize",
    "Graph",
    "Index",
    "Models",
    "Retrieve",
    "Plan",
    "Answer",
    "Check",
    "RAGAS",
)


def diagram(events, elapsed=0, state="Ready"):
    active = events[-1][1] if events else None
    seen = {row[1] for row in events}
    nodes = []
    for stage in STAGES:
        style = "seen" if stage in seen else ""
        if stage == active and state == "Running":
            style = "active"
        if stage == active and state == "Stopped":
            style = "failed"
        nodes.append(f'<span class="{style}">{stage}</span>')
    nodes[6:8] = [" &#8644; ".join(nodes[6:8])]
    flow = " &#8594; ".join(nodes)
    detail = "Ask a question or choose a step in Pipeline."
    log = "No steps yet."
    if events:
        _, _, message, location = events[-1]
        detail = f"{escape(message)}<br><small>{escape(location)}</small>"
        items = "".join(
            f"<li>{t:.1f}s · {stage} · {escape(msg)} · {escape(loc)}</li>"
            for t, stage, msg, loc in reversed(events[-60:])
        )
        log = f'<ol class="execution-log" tabindex="0">{items}</ol>'
    return f'<div class="live"><div class="flow">{flow}</div><b>{state} · {elapsed:.0f}s</b> &nbsp; {detail}</div>', log


def stream(job):
    queue = Queue()
    events = []
    start = monotonic()

    def notify(stage, message, path, function, line):
        queue.put((monotonic() - start, stage, message, f"{path} · {function}() · line {line}"))

    def work():
        token = listener.set(notify)
        try:
            return job()
        finally:
            listener.reset(token)
            queue.put(None)

    with ThreadPoolExecutor(max_workers=1) as pool:
        task = pool.submit(work)
        while True:
            try:
                event = queue.get(timeout=1)
            except Empty:
                yield (diagram(events, monotonic() - start, "Running")[0], gr.skip()), None
                continue
            if event is None:
                break
            events.append(event)
            yield diagram(events, monotonic() - start, "Running"), None
        if task.exception():
            error = task.exception()
            events.append(
                (monotonic() - start, events[-1][1] if events else "", str(error), type(error).__name__)
            )
            yield diagram(events, monotonic() - start, "Stopped"), None
        else:
            yield diagram(events, monotonic() - start, "Done"), task.result()


def execute(pipe, action, mode, number, judge=JUDGE):
    if mode not in ("fact", "decision", "full") or not number or int(number) < 1:
        raise ValueError("Select a mode and a positive run number.")
    if action == "Score latest" and pipe.latest and not report.read(pipe.latest / "samples.json"):
        emit("Check", "No factual answers to score. Use the manual rubric in review.csv.")
        return report.archive(pipe.latest, pipe.latest.name + ".zip", False)
    if action in ("Score latest", "Score graded") or (action == "Run all" and mode != "decision"):
        key = pipe.get_key()
        if not key:
            raise ValueError("Set NVIDIA_API_KEY in Colab Secrets and grant notebook access.")
    if action == "Run all":
        pipe.extract()
        pipe.transform()
        pipe.build()
        archive = pipe.evaluate(mode, number)
        return archive if mode == "decision" else pipe.score(False, key, judge)
    if action == "Score latest" or action == "Score graded":
        return pipe.score(action == "Score graded", key, judge)
    if action == "Evaluate":
        return pipe.evaluate(mode, number)
    return {
        "Extract": pipe.extract,
        "Transform": pipe.transform,
        "Build index": pipe.build,
        "Use saved catalog": lambda: pipe.build(saved=True),
    }[action]()


def presentation(revision, get_key):
    pipe = Pipeline(revision, get_key)

    def retry_models():
        runtime.start_preparation(retry=True)
        return runtime.preparation_status()

    def load_nim():
        key = get_key()
        if not key:
            return gr.skip(), gr.skip(), gr.skip(), "Enable NVIDIA_API_KEY in Colab Secrets and relaunch."
        try:
            models = nim_models(key)
        except (requests.RequestException, KeyError, ValueError, TypeError):
            return gr.skip(), gr.skip(), gr.skip(), "Could not list NIM models. Enter a chat model ID manually."
        count = len(models)
        models = sorted(set(models) | {JUDGE})
        choices = [*LOCAL_MODELS, *models]
        return gr.update(choices=choices), gr.update(choices=choices), gr.update(choices=models), (
            f"Found {count} NIM entries. Choose chat models. Planning and judging require structured output."
        )

    def ask(q, history, session, planner, generator):
        q = q.strip()
        if not q:
            raise gr.Error("Enter a question.")

        def answer():
            chat = session if session and session.index is pipe.active else None
            choices = (planner, generator)
            try:
                if chat is None or chat.choices != choices:
                    fresh = pipe.conversation(*choices)
                    fresh.choices = choices
                    if chat:
                        fresh.topic, fresh.levels, fresh.pending = chat.topic, chat.levels, chat.pending
                    chat = fresh
                earlier = chat.topic, chat.levels, chat.pending
                try:
                    turn = chat.ask(q)
                except Exception:
                    chat.topic, chat.levels, chat.pending = earlier
                    raise
                return chat, turn, ""
            except ModelChoiceError as exc:
                message = str(exc)
            except requests.RequestException as exc:
                code = exc.response.status_code if exc.response is not None else None
                message = "I couldn't reach the selected service. Try again or switch models."
                if code:
                    message = f"The model request failed (HTTP {code}). Check model access or switch models."
            except ValueError:
                message = "I couldn't verify an answer from the available evidence. Try a more specific question or another model."
            except Exception as exc:
                emit("Models", f"Chat unavailable ({type(exc).__name__})")
                message = "I couldn't complete this request. Check the catalog and models, then try again."
            emit("Check", message)
            return chat, None, message

        for panel, result in stream(answer):
            if result is None:
                yield (*panel, *[gr.skip()] * len(chat_outputs))
                continue
            chat, turn, message = result
            messages = [
                *history,
                {"role": "user", "content": q},
                {"role": "assistant", "content": turn["answer"] if turn else message},
            ]
            if turn is None:
                yield (*panel, "", messages, chat, "No verified answer.", "", "", "", None,
                       gr.update(visible=False), "")
                continue
            status = (
                f"{pipe.snapshot} / {turn['tokens']:,} evidence tokens / {len(turn['sources'])} passages  "
                f"\nPlanner: {planner}  \nGenerator: {generator}"
            )
            if turn.get("fallback"):
                status += "  \nCitation check failed. Unverified answer withheld."
            ready = (turn.get("retrieved_contexts") and not turn.get("fallback")
                     and not turn.get("clarification") and turn.get("citation_status") != "uncited_question")
            sample = {k: turn[k] for k in ("question", "answer", "retrieved_contexts")} if ready else None
            yield (
                *panel, "", messages, chat, status, *inspect_turn(turn, chat.index.graph),
                sample, gr.update(visible=bool(ready), interactive=True),
                "Scoring sends this question, answer and passages to NVIDIA NIM." if ready else "",
            )

    def score_answer(sample, judge):
        for panel, values in stream(lambda: pipe.score_chat(sample, judge)):
            if values is None:
                yield *panel, gr.skip(), gr.skip()
                continue
            result = "  \n".join(
                f"**{metric.replace('_', ' ').title()}** {value:.4f}"
                for metric, value in values.items()
            )
            yield *panel, gr.update(interactive=True), f"### RAGAS for this answer / {judge}\n" + result

    def run(action, mode, number, judge):
        old = pipe.active
        yield (
            *diagram([], state="Running"),
            gr.skip(),
            None,
            gr.Dataframe(visible=False),
            *([gr.skip()] * len(chat_outputs)),
        )
        for panel, result in stream(lambda: (execute(pipe, action, mode, number, judge),)):
            reset = old is not pipe.active
            old = pipe.active
            chat_values = clear() if reset else (gr.skip(),) * len(chat_outputs)
            if not result:
                yield *panel, f"**Active catalog** · {pipe.snapshot}", None, gr.skip(), *chat_values
                continue
            file = result[0]
            table = None
            label = f"**Active catalog** · {pipe.snapshot}"
            if file:
                label += f" · {file.name}"
                with ZipFile(file) as z:
                    if "ragas.csv" in z.namelist():
                        label += f" / Judge: {judge}"
                        table = pd.read_csv(z.open("ragas.csv")).round(4)
                    elif "review.csv" in z.namelist():
                        review = pd.read_csv(z.open("review.csv"))
                        columns = ["id", "status", "citation_status", "tokens", "source_coverage"]
                        if (review.group == "manual").all():
                            columns = ["id", "status", "question", "answer", "reference", "citation_status"]
                            label += " / Manual review only"
                        table = review[columns]
            yield (
                *panel,
                label,
                str(file) if file else None,
                gr.Dataframe(value=table, visible=table is not None),
                *chat_values,
            )

    def clear():
        return (
            "",
            [],
            None,
            f"Active catalog: {pipe.snapshot}",
            "Citations appear here.",
            "",
            "",
            None,
            gr.update(visible=False),
            "",
        )

    with gr.Blocks(title="Should I Pull Her?", analytics_enabled=False) as demo:
        gr.Markdown("# Should I Pull Her?")
        initial, steps = diagram([])
        panel = gr.HTML(initial)
        with gr.Accordion("Recent execution steps", open=False):
            log = gr.HTML(steps)
        model_status = gr.Markdown(runtime.preparation_status())
        timer = gr.Timer(3)
        timer.tick(runtime.preparation_status, outputs=model_status, queue=False, show_progress="hidden")
        with gr.Accordion("Chat models and RAGAS judge", open=False):
            gr.Markdown(
                "Choose independently for the next message. Enter a NIM model ID as provider/model "
                "or load the catalog. NIM receives the question and relevant context using your "
                "Colab NVIDIA_API_KEY. Anyone with the share link can use this quota."
            )
            choices = [*LOCAL_MODELS, JUDGE]
            with gr.Row():
                planner = gr.Dropdown(choices, value=LOCAL_MODELS[0], label="Planner", allow_custom_value=True)
                generator = gr.Dropdown(choices, value=LOCAL_MODELS[1], label="Generator", allow_custom_value=True)
                judge = gr.Dropdown([JUDGE], value=JUDGE, label="RAGAS judge (NIM)", allow_custom_value=True)
            with gr.Row():
                catalog = gr.Button("Load NIM models")
                defaults = gr.Button("Restore defaults")
            availability = gr.Markdown()
            gr.Markdown("Pipeline uses local Gemma and Qwen. The selected NIM judge applies to new scores only.")

        with gr.Tab("Chat"):
            session = gr.State(None)
            with gr.Row():
                with gr.Column(scale=7):
                    history = gr.Chatbot(
                        show_label=False,
                        height=310,
                        buttons=["copy"],
                        placeholder="Ask about a team, skill or Motive.",
                    )
                    with gr.Row():
                        question = gr.Textbox(
                            show_label=False, placeholder="Ask in English", scale=5, max_lines=3
                        )
                        send = gr.Button("Ask", elem_id="send", min_width=80)
                    gr.Examples(examples=EXAMPLES, inputs=question, label="Try a question")
                with gr.Column(scale=3, min_width=240):
                    status = gr.Markdown(clear()[3], elem_id="notes")
                    sources = gr.Markdown(clear()[4])
                    with gr.Accordion("Retrieved passages", open=False):
                        evidence = gr.HTML()
                    latest = gr.State(None)
                    score = gr.Button("Score this answer with RAGAS", visible=False)
                    metrics = gr.Markdown()
                    reset = gr.Button("New conversation")
            with gr.Accordion("Planner actions and graph paths", open=False):
                trace = gr.HTML()
        with gr.Tab("Pipeline"):
            label = gr.Markdown(f"**Active catalog** · {SAVED}")
            with gr.Row():
                with gr.Column(scale=3):
                    gr.Markdown("### Catalog")
                    with gr.Row():
                        buttons = [
                            gr.Button(a, min_width=100) for a in ["Extract", "Transform", "Build index"]
                        ]
                    buttons.append(gr.Button("Use saved catalog"))
                    prepare = gr.Button("Prepare models")
                    gr.Markdown(
                        "Transform uses the last extraction or the saved base. Building an index switches the chat and evaluation to that catalog."
                    )
                with gr.Column(scale=4):
                    gr.Markdown("### Evaluation")
                    with gr.Row():
                        mode = gr.Radio(
                            [("Full (21)", "full"), ("Fact (16)", "fact"), ("No correct answer (5)", "decision")],
                            value="full", label="Question set",
                        )
                        number = gr.Number(value=1, minimum=1, precision=0, label="Run number")
                    with gr.Row():
                        buttons.extend([gr.Button("Evaluate"), gr.Button("Score latest")])
                    buttons.append(gr.Button("Run all", variant="primary"))
                    gr.Markdown(
                        "Run all collects fresh data, builds the graph and index, evaluates the selected cases and scores reference answers. No correct answer covers five open-ended questions with manual rubrics. Scoring sends factual answers and evidence to NVIDIA NIM."
                    )
            download = gr.File(label="Latest output", interactive=False)
            table = gr.Dataframe(interactive=False, visible=False)
        with gr.Tab("Report results"):
            facts, decisions = saved_results()
            gr.Markdown("""
### Saved evaluation / 22 December 2026
Qwen3.5-9B Q8_0 used the original prompt with thinking off. Expand a question to see the answer and manual review.

### 16 factual questions
**15 of 16 passed manual review.** RAGAS 0.2.15 scored the same answers from seed 17 using Nemotron 3.5 Super 120B through NVIDIA NIM. Numeric citations were removed before scoring.

* **Context relevance** measures how well the passages address the question. For F04, P04, T01, T03 and T04, the judge saw only the first 7,000 characters for this metric.
* **Faithfulness** measures the share of answer claims supported by the full passages. It can miss omitted conditions.
* **Answer relevancy** measures how closely three questions generated from the answer match the original question using MiniLM embeddings.
""")
            gr.HTML(facts)
            gr.Markdown("""
**T04 failed with high faithfulness.** The judge found support for 11 of 12 claims. Qwen left out two P5 requirements and described Crimson Bloom as Ignis-specific.

**M03 passed with faithfulness of 0.7500.** The judge accepted three claims. The source says extra stacks refresh the duration. It does not explicitly say the damage percentage stays fixed.

**P03 passed with answer relevancy of 0.4120.** Qwen named both skills and the refund interval. The three reconstructed questions omitted the interval.
""")
            buttons.append(gr.Button("Score graded"))
            gr.Markdown("Score graded sends the 16 saved factual answers and passages to NVIDIA NIM. New results appear under Pipeline.")
            gr.Markdown("""
### 5 decision questions
**1 of 15 answers passed the manual rubric.** Each question used the same evidence across three seeds. These are repeated attempts at five questions.

Several recommendations can be valid. The three RAGAS metrics do not directly check ownership, rank requirements or stated assumptions, so these answers were graded manually. Expand a question to compare all three attempts.
""")
            gr.HTML(decisions)
            gr.Markdown("All 15 attempts used valid citation IDs. Only H01 at seed 17 passed. A valid ID confirms that the passage exists. The reviewer checks whether it supports the recommendation.")
        chat_outputs = [question, history, session, status, sources, evidence, trace, latest, score, metrics]
        config = dict(concurrency_id="pipeline", concurrency_limit=1, show_progress="hidden")
        gr.on(
            [question.submit, send.click],
            ask,
            [question, history, session, planner, generator],
            [panel, log, *chat_outputs],
            **config,
        )
        prepare.click(retry_models, outputs=model_status, queue=False)
        catalog.click(load_nim, outputs=[planner, generator, judge, availability], show_progress="minimal")
        defaults.click(lambda: (*LOCAL_MODELS, JUDGE), outputs=[planner, generator, judge], queue=False)
        score.click(score_answer, [latest, judge], [panel, log, score, metrics], **config)
        gr.on([reset.click, history.clear], clear, outputs=chat_outputs, **config)
        for button in buttons:
            button.click(
                run, [button, mode, number, judge], [panel, log, label, download, table, *chat_outputs], **config
            )
    return demo
