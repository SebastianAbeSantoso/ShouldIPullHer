"""The page: Chat, Pipeline and Report results."""
from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep

import gradio as gr
import requests

from . import jobs, views
from .engine import MAX_TOKENS, SEEDS, engine, state

EXAMPLES = [
    "What does Gratia spend on Flowing Shield, who gets the shield and how long does it last?",
    "Firtho with her own signature motive, what do the other three get from it and when does it kick in?",
    "morgane bisa nangkis serangan yang nyala merah ga sih? mati mulu gue gara2 itu",
    "I only have one full set of The Pre-Argent Light and both Susan and Argos want it. Susan sits at 118% ult charge efficiency and Argos at 131%. My main damage dealer is Detective, and I also have a spare Born With a Silver Spoon set. Who should wear what?",
]
LABELS = ["Gratia's shield", "Firtho's own Motive", "Morgane vs kilat merah", "One set, Susan or Argos?"]
LIGHT = "() => { const off = () => document.querySelectorAll('.dark').forEach(e => e.classList.remove('dark')); off(); new MutationObserver(off).observe(document.body, {attributes: true, attributeFilter: ['class']}); }"
one = ThreadPoolExecutor(max_workers=1)


def follow(work):
    """Runs work(tell) beside the page and yields what it tells, then (True, result)."""
    said = []
    job = one.submit(work, said.append)
    seen = None
    while not job.done():
        if said and said[-1] != seen:
            seen = said[-1]
            yield False, seen
        sleep(0.15)
    yield True, job.result()


def ask(question, history, seed):
    question = (question or "").strip()
    if not question:
        raise gr.Error("Write a question first.")
    seed = int(seed)
    talk = [*(history or []), dict(role="user", content=question)]
    say = lambda text: [*talk, dict(role="assistant", content=text)]
    blank = (views.cited(), views.pile(), views.checks(), None, gr.update(visible=False), "")
    while not engine.ready:
        failed = next((p for p in state if state[p][0] == "failed"), "")
        if failed:
            yield "", say(f"The app didn't finish loading. {state[failed][1]}"), views.run(), *blank
            return
        yield "", say("The models are still loading. Your question goes in as soon as they're ready."), views.run(), *blank
        sleep(1)
    turn, text, end = None, "", None
    try:
        yield "", say("Looking for passages…"), views.run("find"), *blank
        for over, value in follow(lambda tell: engine.search(question, tell)):
            if over:
                turn = value
            elif value == "choose":
                yield "", say("Choosing what fits…"), views.run("choose"), *blank
        side = views.pile(turn)
        start = last = monotonic()
        yield "", say("Qwen is working out its checks…"), views.run("write", turn), views.cited(), side, "", None, gr.update(visible=False), ""
        for text, end in engine.write(turn["messages"], seed):
            if monotonic() - last > 0.25:
                last = monotonic()
                shown = engine.shown(text)
                yield ("", say(views.linked(shown, turn) if shown else "Qwen is working out its checks…"), views.run("write", turn, f"Writing, {last - start:.0f} s, try {seed}"),
                       gr.skip(), gr.skip(), views.checks(text), gr.skip(), gr.skip(), gr.skip())
    except (requests.RequestException, RuntimeError, ValueError, KeyError) as error:
        print("ASK FAILED", type(error).__name__, error, flush=True)
        yield "", say(f"This question stopped with an error ({type(error).__name__}). Ask it again."), views.run("", turn), gr.skip(), gr.skip(), views.checks(text), None, gr.update(visible=False), ""
        return
    seconds = monotonic() - start
    answer = engine.shown(text) or (engine.base.shown(text) if end == "stop" else "")
    if not answer:
        said = f"Qwen used all {MAX_TOKENS:,} tokens on its checks and never reached an answer. Try another try number under Settings, or a shorter question."
        yield "", say(said), views.run("", turn, f"Cut at the limit after {seconds:.0f} s"), views.cited(), side, views.checks(text), None, gr.update(visible=False), ""
        return
    latest = dict(question=question, passages=turn["passages"], answer=answer)
    yield ("", say(views.linked(answer, turn) + ("\n\n*Cut off at the token limit.*" if end == "length" else "")), views.run("", turn, f"Answered in {seconds:.0f} s, try {seed}"),
           views.cited(answer, turn), side, views.checks(text), latest, gr.update(visible=bool(jobs.key())), "")


def rate(latest):
    if not latest:
        raise gr.Error("Ask a question first.")
    try:
        for over, value in follow(lambda tell: jobs.score(latest, latest["answer"], tell)):
            yield views.ragas(value, jobs.JUDGE) if over else f'<p class="note">{value}</p>'
    except Exception as error:
        print("RAGAS FAILED", type(error).__name__, error, flush=True)
        yield f'<p class="note">RAGAS stopped ({type(error).__name__}). Your answer is still there, so you can try again.</p>'


def stream(source, flow=False):
    """(stages, lines) while a job prints. The last line, 'exit n', says how it went."""
    held = []
    for line in source:
        if line.startswith("exit "):
            held.append("" if line == "exit 0" else "This step ended with an error.")
            good = line == "exit 0"
            yield (views.etl(held, "done" if good else "failed") if flow else gr.skip()), views.log(held)
            continue
        held.append(line)
        yield (views.etl(held, "working") if flow else gr.skip()), views.log(held)


def build(who):
    yield views.etl((), "working"), views.log(["Starting the build…"])
    yield from stream(jobs.rebuild(who), True)


def check():
    if not engine.ready:
        yield gr.skip(), views.log(["The models are still loading. Try again when all four dots at the top are green."])
        return
    yield gr.skip(), views.log(["Checking…"])
    yield from stream(iter(one.submit(lambda: list(jobs.check_v19())).result()))


def page():
    models = dict(concurrency_id="models", concurrency_limit=1, show_progress="hidden")
    with gr.Blocks(title="Should I Pull Her?", analytics_enabled=False) as demo:
        head = gr.HTML(views.top(), padding=False)
        clock = gr.Timer(2)
        clock.tick(lambda: (views.top(), gr.Timer(active=not engine.ready and "failed" not in {s[0] for s in state.values()})), outputs=[head, clock], queue=False, show_progress="hidden")
        with gr.Tab("Chat"):
            steps = gr.HTML(views.run(), padding=False)
            with gr.Row(equal_height=False):
                with gr.Column(scale=6, min_width=320):
                    talk = gr.Chatbot(show_label=False, height=430, buttons=["copy"], elem_id="talk", placeholder="Ask about a team, a skill or a pull.")
                    with gr.Row():
                        question = gr.Textbox(show_label=False, placeholder="Ask in English or Indonesian", scale=6, max_lines=4, container=False)
                        send = gr.Button("Ask", variant="primary", scale=1, min_width=90)
                    rating = gr.Button("Score this answer with RAGAS", visible=False)
                    marks = gr.HTML(padding=False)
                    gr.Examples(EXAMPLES, question, label="Try one of these", example_labels=LABELS)
                    gr.HTML('<p class="note">Each question is answered on its own, so name your characters again. Check the sources before you spend pulls.</p>', padding=False)
                    with gr.Accordion("Qwen's checks before the answer", open=False):
                        notes = gr.HTML(views.checks(), padding=False)
                    with gr.Accordion("Settings", open=False):
                        seed = gr.Radio([str(s) for s in SEEDS], value=str(SEEDS[0]), label="Try", info="The final run asked every question three times, with these seeds. The same seed gives the same answer.")
                with gr.Column(scale=5, min_width=320):
                    sources = gr.HTML(views.cited(), padding=False)
                    pile = gr.HTML(views.pile(), padding=False)
                    latest = gr.State(None)
        with gr.Tab("Pipeline"):
            gr.HTML("""<div class="sheet"><h3>From the game's texts to v19's data</h3>
<p>Rebuild runs the whole ETL from the saved sources and compares every file with the data v19 uses. It calls no model and leaves the chat as it is.</p>
<p>The team effects were read from the texts once, by Qwen3.5 9B and Qwen4 35B. Claude settled the 28 texts they read differently and one more. On a list of 96 team effects, also made by Claude, v19's data has 92 right. With Qwen4 35B alone it's 85.</p>
<p>The chat searches with FAISS (IndexFlatIP). The final run did the same exact search with a few lines of numpy.</p></div>""", padding=False)
            flow = gr.HTML(views.etl(), padding=False)
            with gr.Row():
                who = gr.Radio(["v19's choices", "Qwen4 35B alone"], value="v19's choices", label="Where the two models differ, use", scale=3)
                go = gr.Button("Rebuild the data", variant="primary", scale=2)
                live = gr.Button("Read three texts with Qwen4 35B" + ("" if jobs.key() else " (saved replies)"), scale=2)
                sure = gr.Button("Check v19 itself", scale=2)
            log = gr.HTML(padding=False)
        with gr.Tab("Report results"):
            for part in views.results():
                gr.HTML(part, padding=False)
        shown = [question, talk, steps, sources, pile, notes, latest, rating, marks]
        gr.on([question.submit, send.click], ask, [question, talk, seed], shown, **models)
        rating.click(rate, latest, marks, **models)
        talk.clear(lambda: ("", [], views.run(), views.cited(), views.pile(), views.checks(), None, gr.update(visible=False), ""), outputs=shown, queue=False)
        go.click(build, who, [flow, log], concurrency_limit=1, show_progress="hidden")
        live.click(lambda: (yield from stream(jobs.read_live())), outputs=[flow, log], concurrency_limit=1, show_progress="hidden")
        sure.click(check, outputs=[flow, log], **models)
    return demo


def launch(port=7860, share=False):
    engine.start()
    demo = page()
    demo.queue(default_concurrency_limit=4).launch(server_port=port, share=share, css=views.css(), js=LIGHT, footer_links=[], quiet=True, prevent_thread_lock=True)
    print("LOCAL", demo.local_url, flush=True)
    if share:
        print("SHARE", demo.share_url or "none", flush=True)
    demo.block_thread()
