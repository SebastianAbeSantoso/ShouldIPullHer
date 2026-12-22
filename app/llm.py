import os
from dataclasses import dataclass, field
from time import sleep

import requests
from dotenv import dotenv_values

from .ingest import ROOT

NIM = "https://integrate.api.nvidia.com/v1"
LOCAL = "http://127.0.0.1:19875/v1"



class ContextOverflow(ValueError):
    pass


def check_context(response):
    if response.status_code in (400, 413, 422):
        detail = response.text.lower()
        if any(term in detail for term in ("exceed_context", "context length", "context size",
                                           "context window", "too many tokens", "n_ctx")):
            raise ContextOverflow("Planner input exceeds the model context")


@dataclass(frozen=True)
class ChatClient:
    url: str
    model: str
    key: str = field(repr=False)

    @classmethod
    def for_generator(cls):
        env = {**dotenv_values(ROOT / ".env", encoding="utf-8-sig"), **os.environ}
        url = (env.get("GENERATOR_BASE_URL") or "http://127.0.0.1:19876/v1").rstrip("/")
        model = env.get("GENERATOR_MODEL") or "Qwen3.5-9B-Q8_0"
        key = "NVIDIA_API_KEY" if url == NIM else "GENERATOR_API_KEY"
        return cls(url, model, env.get(key) or "")

    @classmethod
    def for_planner(cls):
        env = {**dotenv_values(ROOT / ".env", encoding="utf-8-sig"), **os.environ}
        url = (env.get("PLANNER_BASE_URL") or LOCAL).rstrip("/")
        model = env.get("PLANNER_MODEL") or "gemma-4-E4B-it-Q4_K_M"
        name = "NVIDIA_API_KEY" if url == NIM else "PLANNER_API_KEY"
        return cls(url, model, env.get(name) or "")

    def complete(self, prompt, schema=None, *, max_tokens=2048, schema_name="response", system=None):
        if self.url == NIM and not self.key:
            raise ValueError("Isi NVIDIA_API_KEY di .env atau variabel lingkungan")
        headers = {"Authorization": f"Bearer {self.key}"} if self.key else {}
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.0, "max_tokens": max_tokens, "stream": False,
        }
        if system:
            payload["messages"].insert(0, {"role": "system", "content": system})
        if self.url == NIM and self.model.startswith("nvidia/nemotron-3.5-"):
            payload["chat_template_kwargs"] = {"enable_thinking": False}
        if schema and (self.url != NIM or schema_name == "intent"):
            payload["response_format"] = {
                "type": "json_schema", "json_schema": {"name": schema_name, "schema": schema},
            }
        for attempt in range(3):
            try:
                response = requests.post(
                    self.url + "/chat/completions", headers=headers, json=payload,
                    timeout=(10, 240), allow_redirects=False,
                )
            except (requests.Timeout, requests.ConnectionError):
                if attempt == 2:
                    raise
            else:
                if response.status_code not in (429, 500, 502, 503, 504) or attempt == 2:
                    if schema_name == "planner":
                        check_context(response)
                    if schema_name == "planner" and response.status_code in (400, 422) and self.url == LOCAL:
                        return self.native_action(prompt, system, schema)
                    response.raise_for_status()
                    break
            sleep(2 ** (attempt + 1))
        try:
            choice = response.json()["choices"][0]
            answer = choice["message"]["content"]
            if not isinstance(answer, str) or not answer.strip() or choice.get("finish_reason") == "length":
                if schema_name == "planner" and self.url == LOCAL:
                    return self.native_action(prompt, system, schema)
                raise ValueError("Keluaran model kosong atau terpotong")
            return answer
        except (KeyError, IndexError, TypeError) as exc:
            raise ValueError("Respons Chat Completions tidak sesuai") from exc


    def native_action(self, prompt, system, schema):
        import json
        choices = schema["properties"]["action"]["enum"]
        grammar = "root ::= " + " | ".join(json.dumps(json.dumps({"action": n})) for n in choices)
        r = requests.post(self.url.removesuffix("/v1") + "/completion",
                          json=dict(prompt=system + "\n" + prompt + "\nJSON answer:\n", grammar=grammar,
                                    n_predict=128, temperature=0, stream=False), timeout=(10, 240))
        check_context(r)
        r.raise_for_status()
        return r.json()["content"]
