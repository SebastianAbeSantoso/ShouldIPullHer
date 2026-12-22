import gradio as gr
import requests

CSS = """
.gradio-container { max-width: 1160px !important; margin: auto; }
#mast { background: linear-gradient(112deg,#142131,#243c4b); padding: 21px 28px;
        border-bottom: 3px solid #c7a36a; border-radius: 12px; }
#mast h1 { color: #fff9ec; font: 34px Georgia,serif; margin: 5px 0 0; }
#mast small { color: #edd09c; font: 600 11px system-ui; letter-spacing: .17em; }
#send { background: #244859; color: white; border: 0; }
#notes { border-left: 3px solid #c7a36a; padding-left: 14px; }
"""

EXAMPLES = [
    "How much Ammunition does the Detective gain on the fifth strike?",
    "What does Rex unlock at P2?",
    "Which allies boost Cinderella's Ignis damage?",
]


def inspect_turn(turn):
    sources = [
        f"- [{key}]({url})" if url.startswith("https://") else f"- {key}"
        for key, url in turn["citations"].items()
    ]
    details = {
        "intent": turn.get("plan", {}).get("intent"),
        "stop": turn.get("planner_stop", "clarification"),
        "actions": turn["trace"],
        "paths": turn.get("evidence_paths", {}),
    }
    return "\n".join(sources) or "No sources cited.", turn["context"], details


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
        return "", messages, chat, status, *inspect_turn(turn)

    with gr.Blocks(title="Should I Pull Her?", analytics_enabled=False) as demo:
        session = gr.State(None)
        gr.HTML(
            f'<header id="mast"><small>SILVER PALACE &nbsp; / &nbsp; {snapshot}</small><h1>Should I Pull Her?</h1></header>'
        )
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
                    evidence = gr.Textbox(show_label=False, interactive=False, lines=8, max_lines=14)
                with gr.Accordion("Planner actions and graph paths", open=False):
                    trace = gr.JSON(show_label=False)
                reset = gr.Button("New conversation")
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
                {},
            ),
            outputs=outputs,
            concurrency_id="models",
            concurrency_limit=1,
        )
    return demo
