from concurrent.futures import ThreadPoolExecutor
from html import escape
from queue import Empty, Queue
from time import monotonic
from zipfile import ZipFile

import gradio as gr
import pandas as pd

from .activity import emit, listener
from .demo import CSS, EXAMPLES, inspect_turn
from .pipeline import DATA, SAVED, Pipeline

CSS += """
#mast {padding: 13px 22px}
#mast h1 {font-size: 29px}
.flow {display:flex; align-items:center; gap:5px; flex-wrap:wrap; margin-bottom:7px}
.flow span {border:1px solid #7d939980; border-radius:6px; padding:5px 11px; font-size:13px}
.flow .seen {background:#d7e9e6;color:#174944}
.flow .active {background:#244859;color:white;border-color:#244859;box-shadow:inset 0 -3px #dcba7a}
.flow .failed {background:#8c3030;color:white}
.live {padding:12px 16px;border:1px solid #7d939960;border-radius:10px}
.live small {opacity:.85;letter-spacing:.04em}
.live details {font-size:12px;margin-top:6px}
.live summary {cursor:pointer}
.live ol {max-height:150px;overflow:auto}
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
    log = ""
    if events:
        _, _, message, location = events[-1]
        detail = f"{escape(message)}<br><small>{escape(location)}</small>"
        items = "".join(
            f"<li>{t:.1f}s · {stage} · {escape(msg)} · {escape(loc)}</li>"
            for t, stage, msg, loc in reversed(events[-60:])
        )
        log = f"<details><summary>Recent execution steps</summary><ol>{items}</ol></details>"
    return f'<div class="live"><div class="flow">{flow}</div><b>{state} · {elapsed:.0f}s</b> &nbsp; {detail}{log}</div>'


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
                yield diagram(events, monotonic() - start, "Running"), None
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


def execute(pipe, action, mode, number):
    if mode not in ("hard", "full") or not number or int(number) < 1:
        raise ValueError("Select a mode and a positive run number.")
    if action in ("Run all", "Score latest", "Score graded"):
        key = pipe.get_key()
        if not key:
            raise ValueError("Set NVIDIA_API_KEY in Colab Secrets and grant notebook access.")
    if action == "Run all":
        pipe.extract()
        pipe.transform()
        pipe.build()
        pipe.evaluate(mode, number)
        return pipe.score(False, key)
    if action == "Score latest" or action == "Score graded":
        return pipe.score(action == "Score graded", key)
    if action == "Evaluate":
        return pipe.evaluate(mode, number)
    if action == "Prepare models":
        pipe.prepare()
        emit("Models", "Weights verified. The models load in turn when needed.")
        return None
    return {
        "Extract": pipe.extract,
        "Transform": pipe.transform,
        "Build index": pipe.build,
        "Use saved catalog": lambda: pipe.build(saved=True),
    }[action]()


def presentation(revision, get_key):
    pipe = Pipeline(revision, get_key)

    def ask(q, history, session):
        q = q.strip()
        if not q:
            raise gr.Error("Enter a question.")

        def answer():
            chat = session if session and session.index is pipe.active else pipe.conversation()
            earlier = chat.topic, chat.levels, chat.pending
            try:
                turn = chat.ask(q)
            except Exception:
                chat.topic, chat.levels, chat.pending = earlier
                raise
            return chat, turn

        for panel, result in stream(answer):
            if result is None:
                yield (panel,) + (gr.skip(),) * 7
            else:
                chat, turn = result
                messages = [
                    *(history if chat is session else []),
                    {"role": "user", "content": q},
                    {"role": "assistant", "content": turn["answer"]},
                ]
                status = f"{pipe.snapshot} · {turn['tokens']:,} evidence tokens · {len(turn['sources'])} passages"
                yield panel, "", messages, chat, status, *inspect_turn(turn)

    def run(action, mode, number):
        old = pipe.active
        yield (
            diagram([], state="Running"),
            gr.skip(),
            None,
            gr.Dataframe(visible=False),
            *([gr.skip()] * 7),
        )
        for panel, result in stream(lambda: (execute(pipe, action, mode, number),)):
            reset = old is not pipe.active
            old = pipe.active
            chat_values = clear() if reset else (gr.skip(),) * 7
            if not result:
                yield panel, f"**Active catalog** · {pipe.snapshot}", None, gr.skip(), *chat_values
                continue
            file = result[0]
            table = None
            label = f"**Active catalog** · {pipe.snapshot}"
            if file:
                label += f" · {file.name}"
                if action.startswith("Score") or action == "Run all":
                    with ZipFile(file) as z:
                        table = pd.read_csv(z.open("ragas.csv")).round(4)
                elif action == "Evaluate":
                    table = pd.read_csv(pipe.latest / "review.csv")[
                        ["id", "status", "citation_status", "tokens", "source_coverage"]
                    ]
            yield (
                panel,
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
            f"{pipe.snapshot} · Gemma 4 E4B · Qwen3.5 9B",
            "Citations appear here.",
            "",
            {},
        )

    with gr.Blocks(title="Should I Pull Her?", analytics_enabled=False) as demo:
        gr.HTML(
            '<header id="mast"><small>SILVER PALACE &nbsp; / &nbsp; FIELD GUIDE</small><h1>Should I Pull Her?</h1></header>'
        )
        panel = gr.HTML(diagram([]))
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
                        evidence = gr.Textbox(
                            show_label=False, interactive=False, lines=7, max_lines=14
                        )
                    with gr.Accordion("Planner actions and graph paths", open=False):
                        trace = gr.JSON(show_label=False)
                    reset = gr.Button("New conversation")
        with gr.Tab("Pipeline"):
            label = gr.Markdown(f"**Active catalog** · {SAVED}")
            with gr.Row():
                with gr.Column(scale=3):
                    gr.Markdown("### Catalog")
                    with gr.Row():
                        buttons = [
                            gr.Button(a, min_width=100) for a in ["Extract", "Transform", "Build index"]
                        ]
                    buttons.extend([gr.Button("Use saved catalog"), gr.Button("Prepare models")])
                    gr.Markdown(
                        "Transform uses the last extraction or the saved base. Building an index switches the chat and evaluation to that catalog."
                    )
                with gr.Column(scale=4):
                    gr.Markdown("### Evaluation")
                    with gr.Row():
                        mode = gr.Radio(["full", "hard"], value="full", label="Full (21) or hard (6)")
                        number = gr.Number(value=1, minimum=1, precision=0, label="Run number")
                    with gr.Row():
                        buttons.extend([gr.Button("Evaluate"), gr.Button("Score latest")])
                    buttons.append(gr.Button("Run all", variant="primary"))
                    gr.Markdown(
                        "Run all collects fresh data, builds the graph and index, evaluates the selected cases and scores reference answers. Scoring sends questions, answers and passages to NVIDIA NIM."
                    )
            download = gr.File(label="Latest output", interactive=False)
            table = gr.Dataframe(interactive=False, visible=False)
        with gr.Tab("Report results"):
            gr.Markdown(
                "### Saved Qwen results · 22 December 2026\n15 of 16 reference answers passed manual review. The five decision questions were graded separately. Score graded sends these same 16 reference answers to NVIDIA NIM."
            )
            buttons.append(gr.Button("Score graded"))
            gr.Markdown("New scores and downloads appear under Pipeline.")
            gr.Dataframe(value=pd.read_csv(DATA / "ragas.csv").round(4), interactive=False)
        chat_outputs = [question, history, session, status, sources, evidence, trace]
        config = dict(concurrency_id="pipeline", concurrency_limit=1, show_progress="hidden")
        gr.on(
            [question.submit, send.click],
            ask,
            [question, history, session],
            [panel, *chat_outputs],
            **config,
        )
        reset.click(clear, outputs=chat_outputs, **config)
        for button in buttons:
            button.click(
                run, [button, mode, number], [panel, label, download, table, *chat_outputs], **config
            )
    return demo
