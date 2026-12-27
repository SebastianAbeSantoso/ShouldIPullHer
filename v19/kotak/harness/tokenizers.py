"""Exact uncased WordPiece over the bert-base vocabulary (same vocabulary MiniLM uses)."""
import unicodedata
from pathlib import Path
raw = Path(__file__).with_name("vocab_raw.txt").read_text("utf8").split("\n")
V = {}
for i, t in enumerate(raw):
    if t.startswith("▁"): V[("w", t[1:])] = i
    elif t.startswith("[") and t.endswith("]") and len(t) > 2: V[("s", t)] = i
    else: V[("c", t)] = i
UNK = V[("s", "[UNK]")]
class Enc:
    def __init__(s, ids, offsets): s.ids, s.offsets = ids, offsets
def punct(c):
    o = ord(c)
    return 33 <= o <= 47 or 58 <= o <= 64 or 91 <= o <= 96 or 123 <= o <= 126 or unicodedata.category(c).startswith("P")
def words(text):
    cur, start = [], None
    for i, ch in enumerate(text):
        if ch.isspace() or unicodedata.category(ch) in ("Cc", "Cf"):
            if cur: yield cur; cur = []
            continue
        if punct(ch) or 0x4E00 <= ord(ch) <= 0x9FFF:
            if cur: yield cur; cur = []
            yield [(ch, i)]; continue
        for c in unicodedata.normalize("NFD", ch.lower()):
            if unicodedata.category(c) != "Mn": cur.append((c, i))
    if cur: yield cur
class Tokenizer:
    def encode(self, text, add_special_tokens=True):
        ids, off = [], []
        for w in words(text):
            pos, out = 0, []
            while pos < len(w):
                end = len(w)
                while end > pos:
                    s = "".join(c for c, _ in w[pos:end])
                    k = ("c" if pos else "w", s)
                    if k in V: break
                    end -= 1
                if end == pos: out = None; break
                out.append((V[k], (w[pos][1], w[end-1][1] + 1))); pos = end
            if out is None: out = [(UNK, (w[0][1], w[-1][1] + 1))]
            ids += [a for a, _ in out]; off += [b for _, b in out]
        if add_special_tokens: ids = [101, *ids, 102]; off = [(0, 0), *off, (0, 0)]
        return Enc(ids, off)
