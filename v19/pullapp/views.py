"""The HTML pieces of the page."""
import ast
import base64
import json
import re
from html import escape
from pathlib import Path

from .engine import STAND_IN, cards, state

HERE = Path(__file__).parent
ELEMENTS = dict(Ignis="#d1492e", Glacies="#3f8fc4", Fulmen="#7a55c7", Gravitas="#474b8c", Alba="#c39a1f", Ferrugo="#9a5526", Radiatio="#4f9a5b")
CAME = dict(routes="graph routes and plain search", page="its own page", score="picked by the reranker")
FONTS = (("Bodoni Moda", "normal", "400 900", "bodoni-moda-latin-wght-normal"), ("Bodoni Moda", "italic", "400 900", "bodoni-moda-latin-wght-italic"),
         ("Instrument Sans", "normal", "400 700", "instrument-sans-latin-wght-normal"), ("IBM Plex Mono", "normal", "400", "ibm-plex-mono-latin-400-normal"))


def css():
    face = lambda name, style, weight, file: (f'@font-face{{font-family:"{name}";font-style:{style};font-weight:{weight};font-display:swap;'
                                              f'src:url(data:font/woff2;base64,{base64.b64encode((HERE / "fonts" / (file + ".woff2")).read_bytes()).decode()}) format("woff2")}}')
    return "\n".join(face(*f) for f in FONTS) + (HERE / "look.css").read_text("utf8")


def top():
    names = dict(files="Frozen files", search="Search", scorer="Reranker", writer="Writer")
    parts = "".join(f'<div class="{escape(state[p][0])}"><i></i><b>{n}</b><span>{escape(state[p][1] or state[p][0])}</span></div>' for p, n in names.items())
    stand = '<div class="stand">Stand-in models. The layout is real, the answer text and the scores are not.</div>' if STAND_IN else ""
    return (f'<div class="top"><div><h1>Should I Pull <em>Her?</em></h1><p>Silver Palace teams, skills and pulls, answered from the game\'s own texts. Version 19.</p></div>'
            f'<div class="parts">{parts}</div></div>{stand}')


def run(now="", turn=None, wrote="", seconds=None):
    """The four steps of one question. now: find, choose, write or an empty text."""
    info = dict(find="Graph routes, plain search and game rules", score="The reranker reads each passage beside the question", choose="Fills 2,048 tokens", write="Qwen3.5 9B checks, then answers")
    if turn:
        came = [s["came"] for s in turn["sources"]]
        s = turn["seconds"]
        info.update(find=f"{turn['pool']} candidates in {s['pool']:.1f} s", score=f"{turn['pool']} scored in {s['score']:.1f} s",
                    choose=f"{len(came)} passages, {turn['tokens']:,} tokens<br>{came.count('routes')} from routes, {came.count('page')} own pages, {came.count('score')} by score")
    if wrote:
        info["write"] = wrote
    order = ("find", "score", "choose", "write")
    active = dict(find=("find", "score"), choose=("choose",), write=("write",)).get(now, ())
    done = lambda k: bool(turn) and (k != "write" or not now) or now == "choose" and k in ("find", "score")
    names = dict(find="Find", score="Score", choose="Choose", write="Write")
    return '<div class="run">' + "".join(f'<div class="{"now" if k in active else "done" if done(k) else ""}"><b>{names[k]}</b><span>{info[k]}</span></div>' for k in order) + "</div>"


def linked(answer, turn):
    """[3] becomes a link to that passage's source page. A number without a passage stays as it is."""
    def one(m):
        out = []
        for n in re.findall(r"\d+", m[1]):
            i = int(n) - 1
            url = turn["sources"][i]["url"] if 0 <= i < len(turn["sources"]) else ""
            out.append(f"[\\[{n}\\]]({url})" if url.startswith("https://") else f"[{n}]")
        return " ".join(out)
    return re.sub(r"\[(\d+(?:\s*,\s*\d+)*)\]", one, answer)


def numbers(answer):
    return list(dict.fromkeys(int(n) for m in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", answer) for n in re.findall(r"\d+", m)))


def cited(answer="", turn=None):
    rows = []
    held = {n: (c["name"], title) for c in cards(turn["passages"]) for n, title, _ in c["passages"]} if turn else {}
    for n in numbers(answer):
        if n in held:
            name, title = held[n]
            label = escape(name if title == name or title.endswith(" stars") else f"{name}: {title}")
            url = turn["sources"][n - 1]["url"]
            rows.append(f'<li><b>{n}</b>' + (f'<a href="{escape(url)}" target="_blank" rel="noopener">{label}</a>' if url.startswith("https://") else label) + "</li>")
    body = f'<ul class="cited">{"".join(rows)}</ul>' if rows else f'<p class="note">{"This answer cites no passage." if answer else "The passages that the answer cites are listed here."}</p>'
    return f'<div class="side"><h3>Sources cited</h3>{body}</div>'


def pile(turn=None):
    if not turn:
        return '<div class="side"><h3>What Qwen reads</h3><p class="note">Every passage that goes into the prompt, grouped by character or item, with its link to your question.</p></div>'
    out = []
    for c in cards(turn["passages"]):
        color = next((v for k, v in ELEMENTS.items() if c["what"].startswith(k)), "#aab4c2")
        links = "".join(f'<div class="link">{escape(x)}</div>' for x in c["links"])
        rows = "".join(f'<details><summary><span class="n">[{n}]</span> {escape(title)} <span class="came">{CAME[turn["sources"][n - 1]["came"]]}</span></summary><p>{escape(text)}</p></details>'
                       for n, title, text in c["passages"])
        out.append(f'<div class="card"><h4><i style="background:{color}"></i>{escape(c["name"])}</h4><div class="what">{escape(c["what"])}{", named in your question" if c["named"] else ""}</div>{links}{rows}</div>')
    return f'<div class="side"><h3>What Qwen reads: {len(turn["ids"])} passages</h3><div class="pile" tabindex="0">{"".join(out)}</div></div>'


def checks(text="", over=False):
    if not text:
        return '<p class="note">Before it answers, Qwen writes out each option and each condition here. The answer in the chat is the part after "Answer:".</p>'
    part = re.split(r"\**\s*(?:Answer|Jawaban)\s*:\s*\**", text)
    body = "\n".join(part[:-1]) if len(part) > 1 else text
    return f'<div class="checks" tabindex="0">{escape(re.sub(r"^[*]*Checks:[*]*", "", body.strip()).strip())}</div>'


def ragas(values=None, judge=""):
    if not values:
        return ""
    names = dict(context_relevance="Context relevance", faithfulness="Faithfulness", answer_relevancy="Answer relevancy")
    cell = lambda k: f'<div><b>{values[k]:.2f}</b><span>{names[k]}</span></div>' if values.get(k) is not None else f'<div><b>none</b><span>{names[k]}, the judge gave no score</span></div>'
    return f'<div class="side"><h3>RAGAS for this answer</h3><div class="scores">{"".join(map(cell, names))}</div><p class="note">Judge: {escape(judge)}. RAGAS doesn\'t check whether the answer is right.</p></div>'


STAGES = (("Inputs", "every file against its hash"), ("Bronze", "the saved records of Dec 19"), ("Silver", "reviewed rows added and linked"), ("Team effects", "read by two models, checked by code"),
          ("Passages", "at most 256 tokens each"), ("Graph", "sentence patterns, then the effects"), ("Vectors", "MiniLM, one per passage"), ("Compare", "with the frozen v19"))


def plain(step, text):
    """A step's counts in words."""
    try:
        c = ast.literal_eval(text.strip())
    except (ValueError, SyntaxError):
        return text.replace(" of ", " vectors of ", 1) if step == 7 and text[:1].isdigit() else text
    if step == 4:
        return f"{c['texts']} texts read, {c['texts_that_differ']} read differently. {c['effects']} effects, {c['effects_for_others']} of them for others"
    if step == 6:
        return f"{c['nodes']:,} nodes, {c['links']:,} links, {c['BOOSTS_TEAM']} of them BOOSTS_TEAM"
    names = dict(psyche="Psyche upgrades", motives="Motives")
    return ", ".join(f"{v} {names.get(k, k)}" for k, v in c.items())


def etl(lines=(), state_now=""):
    said, last = {}, 0
    for line in lines:
        if m := re.match(r"([1-8])\. (.*)", line):
            last = int(m[1])
            said[last] = plain(last, m[2].partition(": ")[2] or m[2])
        elif last == 6 and line.strip().startswith("Graph with"):
            said[6] = plain(6, line.split(":", 1)[1])
    out = []
    for n, (name, what) in enumerate(STAGES, 1):
        kind = "done" if n in said else "now" if state_now == "working" and n == last + 1 else "bad" if state_now == "failed" and n == last + 1 else ""
        out.append(f'<div class="{kind}"><b>{name}</b><small>{what}</small><span>{escape(said.get(n, ""))}</span></div>')
    return f'<div class="etl">{"".join(out)}</div>'


def log(lines):
    return f'<div class="log" tabindex="0">{escape(chr(10).join(lines))}</div>' if lines else ""


def results():
    r = json.loads((HERE / "results.json").read_text("utf8"))
    names = r["systems"]
    us = lambda n: ' class="us"' if n == "v19" else ""
    head = lambda first: f"<tr><th>{first}</th>" + "".join(f"<th>{n}</th>" for n in names) + "</tr>"
    row = lambda first, values: f"<tr><td>{first}</td>" + "".join(f"<td{us(n)}>{v}</td>" for n, v in zip(names, values)) + "</tr>"
    big = "".join(f'<div{us(n)}><b>{v}</b><span>{n}, of 20</span></div>' for n, v in zip(names, r["total"]))
    grid = '<span></span>' + "".join(f'<span class="h">{t}</span>' for t in r["tiers"])
    for n in names:
        tries = r["tries"][n]
        grid += f'<span{us(n)}>{"<b>v19</b>" if n == "v19" else n}</span>' + "".join('<span class="five">' + "".join(f'<i class="k{v}" title="{n}, Z{t + 1}0{i + 1}: {v} of 3 tries right">{v}</i>' for i, v in enumerate(tries[t * 5:t * 5 + 5])) + "</span>" for t in range(4))
    def bars(metric):
        return f'<div class="bars"><b>{metric}</b>' + "".join(f'<div class="bar{" us" if n == "v19" else ""}" title="{n}: {v:.4f}"><span>{n}</span><u><i style="width:{v * 100:.2f}%"></i></u><span>{v:.4f}</span></div>' for n, v in zip(names, r["ragas"][metric])) + "</div>"
    first = f"""<div class="sheet"><h3>Final run, Dec 27, 2026: 20 locked questions, three tries each</h3>
<div class="big">{big}</div>
<p>A question counts as right when at least two of its three tries are. v19 is clearly ahead of the original on two-link questions, 5 against 2. Over all 20 the gap is 2 questions, which is too small to claim. v9 has one more than v19. No system got a decision right.</p>
<div class="wide"><div class="grid20">{grid}</div></div><p class="note" style="margin-top:10px">Each square is one question. The number is how many of its three tries were right.</p></div>"""
    second = f"""<div class="sheet"><h3>RAGAS: search and answers apart</h3>
<div class="duo"><div><h4>Search</h4>{bars("Context relevance")}</div><div><h4>Answers</h4><div class="trio">{bars("Faithfulness")}{bars("Answer relevancy")}</div></div></div>
<p class="note" style="margin-top:14px">15 factual questions, first try, scale 0 to 1. RAGAS 0.2.15 with Nemotron 3.5 Super 120B as judge. A gap under 0.05 counts as no difference. RAGAS doesn't check whether an answer is right.</p></div>"""
    third = f"""<div class="sheet"><h3>Behind the scores</h3><div class="wide"><table class="rt">
{head("Questions right, of 5")}{"".join(row(t, v) for t, v in zip(r["tiers"], r["right"]))}
{head("Needed passages found")}{"".join(row(t, v) for t, v in zip(r["tiers"], r["passages"]))}
{head("Seconds per question on a T4, median")}{row("Finding passages", r["seconds"][0])}{row("Writing the answer", r["seconds"][1])}</table></div>
<p class="note" style="margin-top:12px">* v19's search was timed later, in this app on a T4 with the same 20 questions. The other times are from the final run.</p>
<p class="note">Five questions a tier is few. The questions, the marking and the grades come from Claude, not from players. Plain RAG and the original keep their old prompt, so their gap to v19 comes from search and prompt together.</p></div>"""
    return first, second, third
