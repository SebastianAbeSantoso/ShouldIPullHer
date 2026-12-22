import os, asyncio, json, math, sys, requests
from pathlib import Path
from ragas import SingleTurnSample
from ragas.metrics import ContextRelevance, Faithfulness, ResponseRelevancy
from ragas.llms.base import BaseRagasLLM
from ragas.embeddings.base import BaseRagasEmbeddings
from ragas.run_config import RunConfig
from langchain_core.outputs import Generation, LLMResult
from app.embeddings import MiniLM

out, model = Path(sys.argv[1]), sys.argv[2]
encoder = MiniLM(offline=True)

class Embeddings(BaseRagasEmbeddings):
    def embed_documents(self, texts):
        return encoder.encode(texts).tolist()

    def embed_query(self, text):
        return self.embed_documents([text])[0]

    async def aembed_documents(self, texts):
        return self.embed_documents(texts)

    async def aembed_query(self, text):
        return self.embed_query(text)

class Judge(BaseRagasLLM):
    def generate_text(self, prompt, n=1, temperature=None, stop=None, callbacks=None):
        generations = []
        for _ in range(n):
            payload = dict(model=model, messages=[dict(role="user", content=prompt.to_string())],
                           temperature=0.3 if self.metric=="answer_relevancy" else 0,
                           seed=42+self.calls+100*self.retry, max_tokens=3072)
            if self.metric != "context_relevance":
                payload["response_format"] = {"type":"json_object"}
                if self.retry:
                    payload["temperature"] = 0.15
                    payload["messages"][0]["content"] += (
                        "\nReturn one complete JSON object following the requested schema. "
                        "Include every required field in each item. Keep reasons brief.")
            if stop:
                payload["stop"] = stop
            self.calls += 1
            r = requests.post("https://api.openai.com/v1/chat/completions",
                              headers={"Authorization": "Bearer " + os.environ["JUDGE_KEY"]},
                              json=payload, timeout=300, allow_redirects=False)
            r.raise_for_status()
            choice = r.json()["choices"][0]
            text = choice["message"]["content"] or ""
            with (out/"judge.jsonl").open("a",encoding="utf8") as log:
                log.write(json.dumps(dict(id=self.case, metric=self.metric, retry=self.retry, seed=payload["seed"],
                                          output=text, finish=choice["finish_reason"]))+"\n")
            if choice["finish_reason"] != "stop" or not text.strip():
                raise ValueError("Incomplete judge response")
            generations.append(Generation(text=text.strip()))
        return LLMResult(generations=[generations])

    async def agenerate_text(self, *args, **kwargs):
        return self.generate_text(*args, **kwargs)

    def is_finished(self, response):
        return True

async def evaluate():
    judge = Judge(run_config=RunConfig(max_retries=2, max_wait=3))
    metrics = dict(context_relevance=ContextRelevance(llm=judge),
                   faithfulness=Faithfulness(llm=judge),
                   answer_relevancy=ResponseRelevancy(llm=judge, embeddings=Embeddings(), strictness=3))
    path = out/"scores.json"
    stamp = out/"judge-model.txt"
    if stamp.exists() and stamp.read_text() != model:
        raise ValueError("Use a new run number when changing judges.")
    stamp.write_text(model)
    scores = json.loads(path.read_text()) if path.exists() else {}
    for row in json.loads((out/"samples.json").read_text()):
        judge.case = row["id"]
        sample = SingleTurnSample(**row["sample"])
        values = scores.setdefault(judge.case, {})
        for name,metric in metrics.items():
            if values.get(name) is not None:
                continue
            for retry in range(2):
                judge.metric, judge.calls, judge.retry = name, 0, retry
                try:
                    value = float(await metric.single_turn_ascore(sample))
                    if not math.isfinite(value):
                        raise ValueError("Non-finite RAGAS score")
                    values[name] = value
                    values.pop(name+"_error", None)
                    break
                except Exception as exc:
                    values[name] = None
                    values[name+"_error"] = repr(exc)
                    with (out/"retries.jsonl").open("a",encoding="utf8") as log:
                        print(json.dumps(dict(id=judge.case,metric=name,retry=retry,error=repr(exc))),file=log)
            print(judge.case, name, values[name], values.get(name+"_error",""), flush=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(scores,indent=2,allow_nan=False))
            tmp.replace(path)

asyncio.run(evaluate())
