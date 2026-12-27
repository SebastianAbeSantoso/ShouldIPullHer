"""The frozen v19 behind two calls: search(question) and write(messages, seed).

No line of v19 is copied or changed here. The files in kotak/ are checked against their hashes, copied to a working folder,
and loaded from there the way run_skor_dua.py, run_merged.py and run_akhir.py load them.
"""
import json
import os
import shutil
import sys
import threading
import time
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT / "kotak"
BOX = Path(os.environ.get("PULLAPP_WORK", ROOT / "jalan"))
LIST_HASH = "8f69f3362349911168c156b811e01e65c6cdfda2c4ba31f71b77a5899c6b2885"
SEEDS = (17, 18, 19)
TEMPERATURE, MAX_TOKENS, PORT = 0.2, 2048, 19876
FAISS = os.environ.get("PULLAPP_FAISS", "1") == "1"
STAND_IN = os.environ.get("STAND_IN", "")

PARTS = ("files", "search", "scorer", "writer")
state = {p: ("waiting", "") for p in PARTS}


def verify(folder=FROZEN):
    """Every frozen file against SHA256SUMS, and that list against its own hash. Returns the number of files."""
    sums = folder / "SHA256SUMS"
    if sha256(sums.read_bytes()).hexdigest() != LIST_HASH:
        raise RuntimeError("kotak/SHA256SUMS isn't the frozen list")
    rows = [line.split(maxsplit=1) for line in sums.read_text().splitlines()]
    wrong = [name for want, name in rows if not (p := folder / name.lstrip("*")).is_file() or sha256(p.read_bytes()).hexdigest() != want]
    if wrong:
        raise RuntimeError(f"{len(wrong)} frozen files differ, the first is {wrong[0]}")
    return len(rows)


def fresh_copy():
    """v19's loader deletes a small stand-in from the folder it runs in, so it runs in a copy and kotak/ stays whole."""
    if BOX.exists():
        shutil.rmtree(BOX)
    shutil.copytree(FROZEN, BOX)
    if FAISS:
        (BOX / "harness" / "faiss.py").unlink()


class Engine:
    def __init__(self):
        self.space = self.server = self.weights = None
        self.failed = ""
        self.lock = threading.Lock()


    def load_search(self):
        """Runs the frozen run_skor_dua.py down to where it starts on its own questions: MiniLM, vectors, graph and reranker."""
        os.environ.update(BOX=str(BOX), SNAPSHOT="2026-12-26")
        if not STAND_IN and not shutil.which("nvidia-smi"):
            raise RuntimeError("No GPU. In Colab, pick Runtime > Change runtime type > T4 GPU.")
        if not STAND_IN:
            import torch, transformers  # noqa: E401,F401  as the script itself does, before the box comes into the path
        for name in [m for m in sys.modules if m.split(".")[0] in ("networkx", "faiss")]:
            del sys.modules[name]
        source = (BOX / "run_skor_dua.py").read_text("utf8")
        head, found, _ = source.partition("\nc = json.loads(Path(sys.argv[2])")
        if not found:
            raise RuntimeError("run_skor_dua.py isn't the frozen one")
        space = {"__name__": "v19", "__file__": str(BOX / "run_skor_dua.py")}
        try:
            exec(compile(head, space["__file__"], "exec"), space)
        except SystemExit as stop:
            raise RuntimeError("No GPU. In Colab, pick Runtime > Change runtime type > T4 GPU.") from stop
        import run_routes
        from app.answer import Conversation
        from papan import base
        from papan.merged import Merged
        from run_facts import Keep
        self.Conversation, self.base, self.Merged, self.Keep, self.info_for = Conversation, base, Merged, Keep, run_routes.info_for
        self.space = space
        import faiss
        self.faiss = getattr(faiss, "__version__", "")
        if FAISS != bool(self.faiss):
            raise RuntimeError(f"v19 loaded {faiss.__file__}, which isn't the FAISS that was asked for")

    def load_writer(self, tell):
        """Downloads llama.cpp and Qwen by hash with the frozen runtime.py. Gemma is skipped, because v19 has no planner."""
        from app import runtime
        from app.activity import listener
        self.runtime, get = runtime, runtime.download
        runtime.download = lambda name, *rest: None if name.startswith("gemma") else get(name, *rest)
        token = listener.set(lambda stage, message, *where: tell(message))
        try:
            self.weights = runtime.prepare_models()[1]
            try:
                self.start_writer()
            except RuntimeError as error:
                print("QWEN SLOW", error, flush=True)
                tell("Qwen was slow to start, trying once more")
                runtime.stop_models()
                self.start_writer()
        finally:
            listener.reset(token)

    def warm_up(self):
        """The first answer on a fresh T4 took 70 seconds longer, while the GPU got its programs ready. A test question takes that wait."""
        case = json.loads((BOX / "periksa.json").read_text("utf8"))
        for n, _ in enumerate(self.write(self.search(case["question"])["messages"], SEEDS[0])):
            if n > 60:
                break

    def start_writer(self):
        self.server = self.runtime.start_model(self.weights, PORT)

    def load(self):
        def again(name, work, reset=lambda: None):
            """A dropped download is tried twice more. Anything else stops here."""
            for left in (2, 1, 0):
                try:
                    return work()
                except Exception as error:
                    if not left or not (isinstance(error, OSError) or type(error).__module__.split(".")[0] in ("requests", "urllib3", "httpx", "httpcore")):
                        raise
                    print("DOWNLOAD DROPPED", name, type(error).__name__, "trying again", flush=True)
                    state[name] = ("working", "The download dropped, trying again")
                    time.sleep(3)
                    reset()

        def part(name, message, work, reset=lambda: None):
            state[name] = ("working", message)
            start = time.monotonic()
            done = again(name, work, reset)
            state[name] = ("ready", f"{done} · {time.monotonic() - start:.0f} s" if done else f"{time.monotonic() - start:.0f} s")
        name = "files"
        try:
            part("files", "Checking the frozen files", lambda: f"{verify()} files match")
            fresh_copy()
            name = "search"
            state["scorer"] = ("working", "Downloading the reranker")
            part("search", "Building vectors and graph", self.load_search, fresh_copy)
            facts = self.space["facts"].index
            state["search"] = ("ready", f"{len(facts.evidence)} passages, {'FAISS ' + self.faiss if self.faiss else 'numpy search'}")
            state["scorer"] = ("ready", "word overlap, stand-in" if STAND_IN else "bge-reranker-v2-m3")
            name = "writer"
            if STAND_IN:
                from app.llm import ChatClient
                self.server = ChatClient(STAND_IN, "stand-in")
                state["writer"] = ("ready", "canned text, stand-in")
            else:
                again("writer", lambda: self.load_writer(lambda message: state.update(writer=("working", message))))
                state["writer"] = ("working", "Warming up with a test question")
                self.warm_up()
                state["writer"] = ("ready", self.server.model)
        except Exception as error:
            self.failed = (str(error) if type(error) is RuntimeError else f"{type(error).__name__}: {error}")[:600]
            for p in PARTS:
                state[p] = state[p] if state[p][0] == "ready" else ("waiting", "")
            state[name] = ("failed", self.failed)
            print("LOAD FAILED", name, self.failed, flush=True)

    def start(self):
        threading.Thread(target=self.load, daemon=True).start()

    @property
    def ready(self):
        return all(state[p][0] == "ready" for p in PARTS)


    def score(self, question):
        """v18's pool with the reranker's scores. If the T4 runs out of memory beside Qwen, Qwen steps aside for this one."""
        try:
            return self.space["run"](question)
        except Exception as error:
            if type(error).__name__ != "OutOfMemoryError":
                raise
            print("GPU memory was full, so Qwen restarts after scoring", flush=True)
        self.runtime.stop_models()
        self.space["torch"].cuda.empty_cache()
        out = self.space["run"](question)
        self.space["torch"].cuda.empty_cache()
        self.start_writer()
        return out

    def search(self, question, tell=lambda step: None):
        """The same calls in the same order as run_merged.py. Returns what the prompt was made of, too."""
        facts, encoder = self.space["facts"], self.space["encoder"]
        encoder.held.clear()
        facts.index.__dict__.pop("route_vectors", None)
        start = time.monotonic()
        tell("score")
        scores, pool_s, score_s = self.score(question)
        tell("choose")
        maker = self.Merged(facts, encoder, question)
        held = {i: scores[i] for i in maker.pool()}
        steps = maker.steps(held)
        maker.steps = lambda *_: steps
        ids = maker.best(held)
        text = maker.text(ids)
        client = self.Keep()
        self.Conversation(facts.index, encoder, "2026-12-26", client=client).generate(
            self.info_for(maker.finder, question, [facts.index.evidence[i] for i in ids], text), evaluate=True, max_tokens=MAX_TOKENS)
        sent = json.loads(client.sent["prompt"])
        came = {}
        for step, label in zip(steps, ("routes", "page", "score")):
            for i in step:
                came.setdefault(i, label)
        evidence = facts.index.evidence
        return dict(
            question=question, ids=ids, passages=sent["passages"], tokens=maker.finder.count_whole(text), pool=len(held),
            messages=self.base.messages(sent["question"], sent["passages"], sent["language"]),
            sources=[dict(id=i, title=evidence[i].title, url=evidence[i].source, came=came[i], score=held.get(i)) for i in ids],
            seconds=dict(pool=pool_s, score=score_s, all=time.monotonic() - start),
        )

    def write(self, messages, seed):
        """Qwen's text as it comes. The request is run_akhir.py's; only stream is on, so that the page can show the text early."""
        import requests
        body = dict(model=self.server.model, messages=messages, temperature=TEMPERATURE, seed=seed, max_tokens=MAX_TOKENS, stream=True)
        with requests.post(self.server.url + "/chat/completions", json=body, timeout=(10, 900), stream=True) as reply:
            reply.raise_for_status()
            text, end = "", None
            for line in reply.iter_lines():
                if not line.startswith(b"data: ") or line == b"data: [DONE]":
                    continue
                choice = json.loads(line[6:])["choices"]
                if choice:
                    text += choice[0].get("delta", {}).get("content") or ""
                    end = choice[0].get("finish_reason") or end
                    yield text, end

    def shown(self, text):
        """What the player reads, by v19's own rule. Empty as long as Qwen hasn't written 'Answer:'."""
        shown = self.base.shown(text)
        return "" if shown == (text or "").strip() else shown


def cards(passages):
    """v19's passage text as cards: name, what it is, how it connects, and the numbered passages."""
    import re
    out = []
    for block in re.split(r"(?m)^CARD ", passages)[1:]:
        head, _, rest = block.partition("\n")
        name, _, what = head.partition(": ")
        links = [line[2:] for line in rest.splitlines() if line.startswith("> ")]
        body = "\n".join(line for line in rest.splitlines() if not line.startswith("> "))
        found = re.split(r"(?m)^\[(\d+)\] ", body)
        out.append(dict(name=name, what=what.replace(" (named in the question)", ""), named="(named in the question)" in what, links=links,
                        passages=[(int(n), *t.strip().partition("\n")[::2]) for n, t in zip(found[1::2], found[2::2])]))
    return out


engine = Engine()
