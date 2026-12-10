"""Teacher LLM client (any OpenAI-compatible endpoint: Ollama locally, Nebius/OpenRouter in the cloud).

Safety rules (they matter because Pavin's keys are the team's only keys):
  * base URL, model and key come ONLY from environment variables TEACHER_BASE_URL / TEACHER_MODEL / TEACHER_API_KEY;
  * the key is never printed, logged, cached or written to any output file;
  * every reply is cached on disk by sha256(model, prompt, temperature, kind), so a re-run costs nothing;
  * failures are retried with backoff; unusable replies raise InvalidReply (the budget guard counts them).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


class InvalidReply(ValueError):
    """The teacher answered, but not in a usable shape (bad JSON, missing lines...)."""


@dataclass
class Reply:
    text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cached: bool = False


@dataclass
class Usage:                       # duck-types the OpenAI `usage` object used by Budget.add
    prompt_tokens: int
    completion_tokens: int


_THINK = re.compile(r"<think>.*?</think>", re.S)


def extract_json(text: str) -> dict:
    """First JSON object in a reply (tolerates code fences and stray text)."""
    text = _THINK.sub("", text).strip()
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise InvalidReply("no JSON object in reply")
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError as e:
        raise InvalidReply(f"bad JSON: {e}") from e


class Teacher:
    def __init__(self, base_url: Optional[str] = None, model: Optional[str] = None, api_key: Optional[str] = None,
                 cache_dir: str | Path | None = ".cache/teacher", retries: int = 3):
        from openai import OpenAI
        self.base_url = base_url or os.environ["TEACHER_BASE_URL"]
        self.model = model or os.environ["TEACHER_MODEL"]
        self._client = OpenAI(base_url=self.base_url, api_key=api_key or os.environ.get("TEACHER_API_KEY", "none"), timeout=180)
        self.cache = Path(cache_dir) if cache_dir else None
        if self.cache:
            self.cache.mkdir(parents=True, exist_ok=True)
        self.retries = retries
        self.name = self.model                      # what goes into `provenance` (never the key or URL secrets)

    def _key(self, prompt, temperature, kind) -> str:
        return hashlib.sha256(json.dumps([self.model, prompt, temperature, kind]).encode()).hexdigest()

    def complete(self, prompt: str, temperature: float, kind: str = "text", max_tokens: int = 1500) -> Reply:
        key = self._key(prompt, temperature, kind)
        f = self.cache / f"{key}.json" if self.cache else None
        if f and f.exists():
            d = json.loads(f.read_text())
            return Reply(d["text"], d["pt"], d["ct"], cached=True)
        last: Exception | None = None
        for attempt in range(self.retries):
            try:
                extra = {"response_format": {"type": "json_object"}} if kind == "json" else {}
                if os.environ.get("TEACHER_REASONING"):
                    extra["reasoning_effort"] = os.environ["TEACHER_REASONING"]
                r = self._client.chat.completions.create(
                    model=self.model, messages=[{"role": "user", "content": prompt}], temperature=temperature,
                    max_tokens=max_tokens, **extra)
                text = _THINK.sub("", r.choices[0].message.content or "").strip()
                u = r.usage
                rep = Reply(text, getattr(u, "prompt_tokens", 0) or 0, getattr(u, "completion_tokens", 0) or 0)
                if f:
                    f.write_text(json.dumps({"text": rep.text, "pt": rep.prompt_tokens, "ct": rep.completion_tokens}))
                return rep
            except Exception as e:                  # network / rate limit: back off and retry
                last = e
                time.sleep(2 ** attempt)
        raise RuntimeError(f"teacher failed after {self.retries} tries: {type(last).__name__}") from last


class FakeTeacher:
    """Deterministic stand-in for tests and dry runs: no network, no key. `responder(prompt, kind) -> str`."""
    name = "fake-teacher"

    def __init__(self, responder):
        self.responder, self.calls = responder, 0

    def complete(self, prompt: str, temperature: float, kind: str = "text", max_tokens: int = 1500) -> Reply:
        self.calls += 1
        text = self.responder(prompt, kind)
        return Reply(text, len(prompt) // 4, len(text) // 4)
