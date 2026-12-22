from html import escape

import gradio as gr
import requests

from .trace import trace_view

CSS = """
.gradio-container { max-width: 1160px !important; margin: auto; }
.passages, .routes, .steps, .execution-log {
    overflow: auto; overscroll-behavior: contain; scrollbar-gutter: stable;
}
.passages {max-height: 390px; white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.55}
.trace-view {font-size:14px; min-width:0; overflow-wrap:anywhere}
.trace-view small {display:block; opacity:.8; font-size:12px}
.steps, .path {display:flex; align-items:center; gap:10px; padding:8px 0}
.steps {max-width:100%; padding-bottom:14px}
.step, .vertex {border:1px solid #7d939980; border-radius:8px; padding:8px 12px}
.step {flex:0 0 200px}
.step .vertex {display:inline-block; padding:3px 6px; max-width:145px; vertical-align:middle}
.vertex {background:#5caaa018; flex-shrink:0; max-width:220px}
.routes {max-height:420px}
.route {width:fit-content; min-width:100%; border-bottom:1px solid #7d939945; padding:6px 0 12px}
.route small {max-width:70vw}
.link-label {text-align:center; font-size:12px; white-space:nowrap}
.link-label b {display:block; font-size:22px; line-height:1}
#send { background: #244859; color: white; border: 0; }
#notes { border-left: 3px solid #c7a36a; padding-left: 14px; }
"""

EXAMPLES = [
    "How much Ammunition does the Detective gain on the fifth strike?",
    "What does Rex unlock at P2?",
    "Which allies boost Cinderella's Ignis damage?",
]


def inspect_turn(turn, graph):
    sources = [
        f"- [{key}]({url})" if url.startswith("https://") else f"- {key}"
        for key, url in turn["citations"].items()
    ]
    passages = f'<div class="passages" role="region" aria-label="Retrieved passages" tabindex="0">{escape(turn["context"])}</div>'
    return "\n".join(sources) or "No sources cited.", passages, trace_view(turn, graph)


def interface(conversation, snapshot):
    def respond(question, history, session, progress=gr.Progress()):
        question = question.strip()
        if not question:
            raise gr.Error("Enter a question.")
        chat = session or conversation()
        previous = chat.topic, chat.levels, chat.pending
        try:
            progress(0.1, desc="Gemma · Planning and retrieving evidence")
            turn = chat.prepare(question)
            if not turn.get("clarification"):
                progress(0.6, desc="Qwen · Writing the answer")
                chat.generate(turn)
        except (ValueError, RuntimeError, requests.RequestException) as error:
            chat.topic, chat.levels, chat.pending = previous
            raise gr.Error(str(error)) from error
        messages = [
            *history,
            {"role": "user", "content": question},
            {"role": "assistant", "content": turn["answer"]},
        ]
        status = f"{turn['tokens']:,} evidence tokens · {len(turn['sources'])} passages"
        return "", messages, chat, status, *inspect_turn(turn, chat.index.graph)

    with gr.Blocks(title="Should I Pull Her?", analytics_enabled=False) as demo:
        session = gr.State(None)
        gr.Markdown("# Should I Pull Her?")
        with gr.Row():
            with gr.Column(scale=7):
                history = gr.Chatbot(
                    show_label=False,
                    height=390,
                    buttons=["copy"],
                    placeholder="Ask about a team, skill or Motive.",
                )
                with gr.Row():
                    question = gr.Textbox(
                        show_label=False, placeholder="Ask a question in English", scale=5, max_lines=3
                    )
                    send = gr.Button("Ask", elem_id="send", scale=1, min_width=82)
                gr.Examples(examples=EXAMPLES, inputs=question, label="Try a question")
            with gr.Column(scale=3, min_width=260):
                gr.Markdown("### Latest answer")
                status = gr.Markdown("Gemma 4 E4B · Qwen3.5 9B", elem_id="notes")
                sources = gr.Markdown("Cited sources will appear here.")
                with gr.Accordion("Retrieved passages", open=False):
                    evidence = gr.HTML()
                reset = gr.Button("New conversation")
        with gr.Accordion("Planner actions and graph paths", open=False):
            trace = gr.HTML()
        outputs = [question, history, session, status, sources, evidence, trace]
        gr.on(
            [question.submit, send.click],
            respond,
            [question, history, session],
            outputs,
            concurrency_id="models",
            concurrency_limit=1,
            show_progress="minimal",
        )
        reset.click(
            lambda: (
                "",
                [],
                None,
                "Gemma 4 E4B · Qwen3.5 9B",
                "Cited sources will appear here.",
                "",
                "",
            ),
            outputs=outputs,
            concurrency_id="models",
            concurrency_limit=1,
        )
    return demo
