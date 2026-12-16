import argparse
import asyncio
import csv
import hashlib
import json
import math
import os
from datetime import datetime
from getpass import getpass
from pathlib import Path
from statistics import mean

from dotenv import load_dotenv

os.environ["RAGAS_DO_NOT_TRACK"] = "true"

import numpy as np
import onnxruntime as ort
import requests
from langchain_community.document_loaders import TextLoader
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.outputs import Generation, LLMResult
from langchain_text_splitters import RecursiveCharacterTextSplitter
from ragas import SingleTurnSample
from ragas.embeddings import LangchainEmbeddingsWrapper
from ragas.llms import BaseRagasLLM
from ragas.metrics import ContextRelevance, Faithfulness, ResponseRelevancy
from ragas.run_config import RunConfig
from tokenizers import Tokenizer

GENERATOR = "qwen/qwen4-35b-a3b"
JUDGE = "nvidia/nemotron-3-ultra-550b-a55b"
API = "https://integrate.api.nvidia.com/v1/chat/completions"
ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
OUT = ROOT / "results"
FIELDS = ["faithfulness", "answer_relevancy", "nv_context_relevance"]
EMB = "Xenova/all-MiniLM-L6-v2/resolve/751bff37182d3f1213fa05d7196b954e230abad9/"
ASSETS = {
    "model_quantized.onnx": (
        EMB + "onnx/model_quantized.onnx",
        "afdb6f1a0e45b715d0bb9b11772f032c399babd23bfc31fed1c170afc848bdb1",
    ),
    "tokenizer.json": (
        EMB + "tokenizer.json",
        "da0e79933b9ed51798a3ae27893d3c5fa4a201126cef75586296df9b4d2c62a0",
    ),
}


def asset(name):
    path = ROOT / "models" / name
    path.parent.mkdir(exist_ok=True)
    url, expected = ASSETS[name]
    if not path.exists():
        print("Downloading", name, flush=True)
        tmp = path.with_suffix(".part")
        with requests.get("https://huggingface.co/" + url, stream=True, timeout=150) as r:
            r.raise_for_status()
            with tmp.open("wb") as f:
                for block in r.iter_content(1024**2):
                    f.write(block)
    else:
        tmp = path
    with tmp.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != expected:
            raise ValueError(f"Checksum failed: {tmp}")
    if tmp != path:
        tmp.replace(path)
    return str(path)


class MiniLM(Embeddings):
    def __init__(self):
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        self.net = ort.InferenceSession(
            asset("model_quantized.onnx"), opts, providers=["CPUExecutionProvider"]
        )
        self.tok = Tokenizer.from_file(asset("tokenizer.json"))
        self.tok.no_padding()
        self.tok.enable_truncation(max_length=256)

    def embed_query(self, text):
        ids = np.array([self.tok.encode(text).ids], dtype=np.int64)
        x = self.net.run(
            None,
            dict(
                input_ids=ids,
                attention_mask=np.ones_like(ids),
                token_type_ids=np.zeros_like(ids),
            ),
        )[0][0].mean(axis=0)
        return (x / np.linalg.norm(x)).tolist()

    def embed_documents(self, texts):
        return [self.embed_query(t) for t in texts]


def chat(model, system, user, schema=None, temperature=0, limit=512):
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": temperature,
        "max_tokens": limit,
        "stream": False,
    }

    if model == GENERATOR:
        payload["chat_template_kwargs"] = {"enable_thinking": False}
    else:
        payload["reasoning_effort"] = "medium"
        payload["max_tokens"] = 4096

    if schema:
        payload["messages"][0]["content"] += (
            "\nReturn only valid JSON matching this schema: "
            + json.dumps(schema)
        )
    headers = {"Authorization": "Bearer " + API_KEY}
    response = requests.post(API, json=payload, headers=headers, timeout=(15, 180))
    errors = {
        401: "Periksa NVIDIA_API_KEY.",
        402: "Kredit NVIDIA NIM tidak cukup.",
        429: "Batas permintaan tercapai. Coba lagi nanti.",
    }
    if not response.ok:
        detail = errors.get(response.status_code, "Periksa ID model dan dukungan JSON schema.")
        raise RuntimeError(f"NVIDIA NIM HTTP {response.status_code}. {detail}")
    data = response.json()
    if data.get("error") or not data.get("choices"):
        raise RuntimeError("NVIDIA NIM tidak mengembalikan jawaban.")
    choice = data["choices"][0]
    content = choice.get("message", {}).get("content")
    if not content or choice.get("finish_reason") in ("length", "error"):
        raise RuntimeError(f"Jawaban {model} kosong atau terpotong.")
    return content.strip()


def build_index(emb):
    path = ROOT / "data/characters.txt"
    text = TextLoader(str(path), encoding="utf-8").load()[0].page_content
    documents = []
    for block in text.strip().split("\n\n"):
        key = block.split("]", 1)[0].lstrip("[")
        documents.append(
            Document(page_content=block, metadata={"source": path.name, "id": key})
        )
    splitter = RecursiveCharacterTextSplitter(chunk_size=300, chunk_overlap=50)
    chunks = splitter.split_documents(documents)
    db = FAISS.from_documents(chunks, emb)
    print(
        f"{path.name}: {len(documents)} bagian | {len(chunks)} chunk | "
        f"{db.index.ntotal} vektor | dimensi {db.index.d}",
        flush=True,
    )
    return db


def answer(model, db, question):
    hits = db.similarity_search(question, k=3)
    contexts = [d.page_content for d in hits]
    refs = [d.metadata["id"] for d in hits]
    system = (
        "Use only the three Silver Palace notes below. Answer in one factual English "
        "sentence naming the character. If evidence is missing, say I don't know. "
        "Return JSON with answer and sources. Copy only the IDs of supporting notes "
        "into sources. Choose NONE only for an unknown answer. Do not add citations inside answer."
    )
    schema = {
        "type": "object",
        "properties": {
            "answer": {"type": "string"},
            "sources": {
                "type": "array",
                "items": {"type": "string", "enum": refs + ["NONE"]},
                "minItems": 1,
                "maxItems": 3,
            },
        },
        "required": ["answer", "sources"],
    }
    prompt = "\n\n".join(contexts) + "\n\nQuestion: " + question
    result = json.loads(chat(model, system, prompt, schema))
    picked = list(dict.fromkeys(result["sources"]))
    if picked == ["NONE"]:
        picked = []
        result["answer"] = "I don't know."
    elif not picked or not set(picked) <= set(refs):
        raise ValueError("ID sumber di luar hasil pencarian.")
    return dict(
        user_input=question,
        response=result["answer"],
        retrieved_contexts=contexts,
        retrieved_ids=refs,
        source=hits[0].metadata["source"],
        citations=picked,
    )


def display(row):
    print(row["user_input"])
    print(row["response"])
    print("Sumber:", row["source"], ", ".join(row["citations"]) or "(tanpa kutipan)")
    print("Top-3:", ", ".join(row["retrieved_ids"]), flush=True)


class NvidiaJudge(BaseRagasLLM):
    def __init__(self, model, log):
        super().__init__(run_config=RunConfig(max_retries=1))
        self.model, self.log = model, log

    def is_finished(self, response):
        return True

    def generate_text(self, prompt, n=1, temperature=0, stop=None, callbacks=None):
        text = prompt.to_string()
        schema = None
        for line in text.splitlines():
            if line.startswith("{") and '"type": "object"' in line:
                schema, _ = json.JSONDecoder().raw_decode(line)
                break
        if schema and "statements" in schema.get("properties", {}):
            schema["properties"]["statements"]["minItems"] = 1
        if schema and "$defs" in schema:
            for spec in schema["$defs"].values():
                if "verdict" in spec.get("properties", {}):
                    spec["properties"]["verdict"]["enum"] = [0, 1]
        generations = []
        for _ in range(n):
            is_question = schema and "noncommittal" in schema.get("properties", {})
            temp = 0.45 if is_question else (temperature or 0)
            reply = chat(
                self.model,
                "Follow the scoring instructions precisely. Be concise.",
                text,
                schema,
                temp,
                1024 if schema else 32,
            )
            self.log.write(
                json.dumps(dict(id=self.key, metric=self.metric, output=reply)) + "\n"
            )
            self.log.flush()
            generations.append(Generation(text=reply))
        return LLMResult(generations=[generations])

    async def agenerate_text(self, *args, **kwargs):
        return self.generate_text(*args, **kwargs)


def save(scores):
    with (OUT / "evaluation.csv").open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["id", *FIELDS, "recall_at_3"])
        writer.writeheader()
        writer.writerows(scores)


async def evaluate():
    rows = loadlines("responses.jsonl")
    tests = json.loads((ROOT / "questions.json").read_text(encoding="utf8"))
    if [r["id"] for r in rows] != [t[0] for t in tests]:
        raise ValueError("Jalankan SilverPalace.py --batch sampai selesai.")
    corpus = {
        b[1 : b.index("]")]: b
        for b in (ROOT / "data/characters.txt")
        .read_text(encoding="utf8")
        .strip()
        .split("\n\n")
    }
    for row, (key, question, reference, gold) in zip(rows, tests, strict=True):
        ids = row["retrieved_ids"]
        if (row["user_input"], row["reference"], row["gold"]) != (question, reference, gold):
            raise ValueError(f"{key}: data acuan berbeda dari questions.json.")
        if len(ids) != 3 or [corpus.get(i) for i in ids] != row["retrieved_contexts"]:
            raise ValueError(f"{key}: konteks berbeda dari characters.txt.")
        if not set(row["citations"]) <= set(ids) or not row["response"].strip():
            raise ValueError(f"{key}: periksa sumber dan jawaban.")
    if len({r["generator"] for r in rows}) != 1:
        raise ValueError("Ada lebih dari satu generator dalam berkas.")
    folder = OUT / "archive" / datetime.now().strftime("%Y%m%d-%H%M%S")
    for name in ("evaluation.csv", "judge.jsonl", "judge_model.txt"):
        if (OUT / name).exists():
            folder.mkdir(parents=True, exist_ok=True)
            (OUT / name).rename(folder / name)
    with (OUT / "judge.jsonl").open("w", encoding="utf8") as log:
        judge = NvidiaJudge(JUDGE, log)
        print("Judge:", judge.model)
        (OUT / "judge_model.txt").write_text(judge.model, encoding="utf8")
        metrics = [
            Faithfulness(llm=judge),
            ResponseRelevancy(
                llm=judge, embeddings=LangchainEmbeddingsWrapper(MiniLM()), strictness=3
            ),
            ContextRelevance(llm=judge),
        ]
        scores = []
        for r in rows:
            sample = SingleTurnSample(
                user_input=r["user_input"],
                response=r["response"],
                retrieved_contexts=r["retrieved_contexts"],
            )
            judge.key = r["id"]
            s = {
                "id": r["id"],
                "recall_at_3": len(set(r["gold"]) & set(r["retrieved_ids"])) / len(r["gold"]),
            }
            for m in metrics:
                judge.metric = m.name
                s[m.name] = float(await m.single_turn_ascore(sample))
                if not math.isfinite(s[m.name]):
                    raise ValueError(
                        f"{r['id']} {m.name}: periksa hasil penilai di judge.jsonl."
                    )
                print(r["id"], m.name, round(s[m.name], 4), flush=True)
            scores.append(s)
            save(scores)
        print("\nHasil Evaluasi RAGAS")
        for metric in FIELDS + ["recall_at_3"]:
            score = mean(s[metric] for s in scores)
            print(f"{metric:<25} {score:.4f}")


def loadlines(file):
    return [json.loads(line) for line in (OUT / file).read_text(encoding="utf8").splitlines()]


def batch(db):
    tests = json.loads((ROOT / "questions.json").read_text(encoding="utf8"))
    if OUT.exists():
        saved = ROOT / datetime.now().strftime("results-%Y%m%d-%H%M%S")
        OUT.rename(saved)
        print("Hasil sebelumnya:", saved.name)
    OUT.mkdir()
    with (OUT / "responses.jsonl").open("w", encoding="utf8") as file:
        for key, question, reference, gold in tests:
            row = answer(GENERATOR, db, question)
            row.update(id=key, generator=GENERATOR, reference=reference, gold=gold)
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
            file.flush()
            display(row)


def main():
    global API_KEY
    parser = argparse.ArgumentParser(description="Silver Palace | NVIDIA NIM")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--batch", action="store_true", help="Jawab sepuluh pertanyaan")
    action.add_argument("--evaluate", action="store_true", help="Nilai jawaban dengan RAGAS")
    args = parser.parse_args()
    if args.evaluate and not (OUT / "responses.jsonl").is_file():
        raise ValueError("Jalankan py SilverPalace.py --batch terlebih dahulu.")
    API_KEY = (os.getenv("NVIDIA_API_KEY") or getpass("NVIDIA API key: ")).strip()
    if not API_KEY:
        raise ValueError("API key diperlukan.")
    if args.evaluate:
        asyncio.run(evaluate())
        return
    print("Generator:", GENERATOR)
    db = build_index(MiniLM())
    if args.batch:
        batch(db)
        return
    while True:
        question = input("Question (exit to quit): ").strip()
        if question.lower() == "exit":
            return
        if question:
            display(answer(GENERATOR, db, question))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, KeyError, FileNotFoundError, requests.RequestException) as exc:
        raise SystemExit(str(exc)) from None
