import json
import re
from dataclasses import dataclass, field
from time import sleep

import requests

from .activity import emit

LOCAL = "http://127.0.0.1:19875/v1"
LOCAL_QWEN = "http://127.0.0.1:19876/v1"
NIM = "https://integrate.api.nvidia.com/v1"


def nim_model_id(name):
    return bool(re.fullmatch(r"[\w.-]+/[\w.-]+", name, re.ASCII))


def nim_models(key):
    response = requests.get(
        NIM + "/models", headers={"Authorization": f"Bearer {key}"},
        timeout=(5, 15), allow_redirects=False,
    )
    response.raise_for_status()
    return sorted({m["id"] for m in response.json()["data"] if nim_model_id(m["id"])})


class ContextOverflow(ValueError):
    pass


def check_context(response):
    if response.status_code in (400, 413, 422):
        detail = response.text.lower()
        if any(
            term in detail
            for term in (
                "exceed_context",
                "context length",
                "context size",
                "context window",
                "too many tokens",
                "n_ctx",
            )
        ):
            raise ContextOverflow("Planner input exceeds the model context")


@dataclass(frozen=True)
class ChatClient:
    url: str
    model: str
    api_key: str = field(default="", repr=False)

    @classmethod
    def for_generator(cls):
        return cls(LOCAL_QWEN, "Qwen3.5-9B-Q8_0")

    @classmethod
    def for_planner(cls):
        return cls(LOCAL, "gemma-4-E4B-it-Q4_K_M")

    def complete(self, prompt, schema=None, *, max_tokens=2048, schema_name="response", system=None):
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.0,
            "max_tokens": max_tokens,
            "stream": False,
        }
        if system:
            payload["messages"].insert(0, {"role": "system", "content": system})
        if schema:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": schema_name, "schema": schema},
            }
        headers = {}
        if self.url == NIM:
            headers["Authorization"] = f"Bearer {self.api_key}"
        stage = "Plan" if schema else "Answer"
        emit(stage, f"{self.model} is processing the {schema_name} request")
        for attempt in range(3):
            try:
                response = requests.post(
                    self.url + "/chat/completions",
                    json=payload,
                    headers=headers,
                    timeout=(10, 240),
                    allow_redirects=False,
                )
            except (requests.Timeout, requests.ConnectionError):
                if attempt == 2:
                    raise
            else:
                if response.status_code not in (429, 500, 502, 503, 504) or attempt == 2:
                    if schema:
                        check_context(response)
                    if self.url == NIM and schema and response.status_code in (400, 422) and attempt < 2:
                        if payload.get("response_format", {}).get("type") == "json_schema":
                            payload["response_format"] = {"type": "json_object"}
                            payload["messages"][-1]["content"] += (
                                "\nReturn only JSON matching this schema: " + json.dumps(schema)
                            )
                        else:
                            payload.pop("response_format", None)
                        continue
                    if (
                        schema_name == "planner"
                        and response.status_code in (400, 422)
                        and self.url in (LOCAL, LOCAL_QWEN)
                    ):
                        return self.native_action(prompt, system, schema)
                    response.raise_for_status()
                    break
            sleep(2 ** (attempt + 1))
        try:
            choice = response.json()["choices"][0]
            answer = choice["message"]["content"]
            if (
                not isinstance(answer, str)
                or not answer.strip()
                or choice.get("finish_reason") == "length"
            ):
                if schema_name == "planner" and self.url in (LOCAL, LOCAL_QWEN):
                    return self.native_action(prompt, system, schema)
                raise ValueError("Keluaran model kosong atau terpotong")
            return answer
        except (KeyError, IndexError, TypeError) as exc:
            raise ValueError("Respons Chat Completions tidak sesuai") from exc

    def native_action(self, prompt, system, schema):
        choices = schema["properties"]["action"]["enum"]
        grammar = "root ::= " + " | ".join(json.dumps(json.dumps({"action": n})) for n in choices)
        r = requests.post(
            self.url.removesuffix("/v1") + "/completion",
            json=dict(
                prompt=system + "\n" + prompt + "\nJSON answer:\n",
                grammar=grammar,
                n_predict=128,
                temperature=0,
                stream=False,
            ),
            timeout=(10, 240),
        )
        check_context(r)
        r.raise_for_status()
        return r.json()["content"]
