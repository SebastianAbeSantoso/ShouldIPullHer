import os
from dataclasses import dataclass, field
from time import sleep

import requests
from dotenv import dotenv_values

from .ingest import ROOT

NIM = "https://integrate.api.nvidia.com/v1"
LOCAL = "http://127.0.0.1:19875/v1"
GEMMA = "gemma-3-4b-it-Q4_K_M"


@dataclass(frozen=True)
class ChatClient:
    url: str
    model: str
    key: str = field(repr=False)

    @classmethod
    def for_planner(cls):
        env = {**dotenv_values(ROOT / ".env", encoding="utf-8-sig"), **os.environ}
        url = (env.get("PLANNER_BASE_URL") or LOCAL).rstrip("/")
        model = env.get("PLANNER_MODEL") or GEMMA
        name = "NVIDIA_API_KEY" if url == NIM else "PLANNER_API_KEY"
        return cls(url, model, env.get(name) or "")

    @classmethod
    def for_effects(cls):
        env = {**dotenv_values(ROOT / ".env", encoding="utf-8-sig"), **os.environ}
        url = (env.get("EFFECTS_BASE_URL") or LOCAL).rstrip("/")
        model = env.get("EFFECTS_MODEL") or GEMMA
        name = "NVIDIA_API_KEY" if url == NIM else "EFFECTS_API_KEY"
        return cls(url, model, env.get(name) or "")

    def complete(self, prompt, schema=None, *, max_tokens=2048, schema_name="effects"):
        if self.url == NIM and not self.key:
            raise ValueError("Isi NVIDIA_API_KEY di .env atau variabel lingkungan")
        headers = {"Authorization": f"Bearer {self.key}"} if self.key else {}
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.0, "max_tokens": max_tokens, "stream": False,
        }
        if schema and self.url == LOCAL:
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
                    response.raise_for_status()
                    break
            sleep(2 ** (attempt + 1))
        try:
            choice = response.json()["choices"][0]
            answer = choice["message"]["content"]
            if not isinstance(answer, str) or not answer.strip() or choice.get("finish_reason") == "length":
                raise ValueError("Keluaran model kosong atau terpotong")
            return answer
        except (KeyError, IndexError, TypeError) as exc:
            raise ValueError("Respons Chat Completions tidak sesuai") from exc
