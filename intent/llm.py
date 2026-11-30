"""LLM intent backend: any OpenAI-compatible ``/chat/completions`` endpoint.

Works with Ollama (``http://localhost:11434/v1``), LiteLLM, vLLM, OpenAI, etc.
Configured via environment variables:

    AGENTSHELF_LLM_BASE_URL   default http://localhost:11434/v1
    AGENTSHELF_LLM_MODEL      default qwen3:4b
    AGENTSHELF_LLM_API_KEY    default "ollama" (Ollama ignores it)
    AGENTSHELF_LLM_TIMEOUT    seconds, default 60

The request asks for JSON-schema structured output (``response_format`` of type
``json_schema``). The reply is validated against ``schema.json``; on failure we
retry once (feeding the validation error back), then fall back to the rules
backend. Only the standard library is used for HTTP, and the transport is
injectable so tests can mock it.
"""

from __future__ import annotations

import copy
import json
import os
import re
import urllib.request
from pathlib import Path
from typing import Callable

import jsonschema

from .rules import parse_rules

HERE = Path(__file__).resolve().parent
SCHEMA: dict = json.loads((HERE / "schema.json").read_text(encoding="utf-8"))
FEWSHOT: list[dict] = json.loads((HERE / "fewshot.json").read_text(encoding="utf-8"))
_VALIDATOR = jsonschema.Draft202012Validator(SCHEMA)

SYSTEM_PROMPT = """You convert a shopper's request into a structured shopping intent.
The request may be English, Mandarin (Simplified or Traditional), Cantonese, or code-mixed English + Chinese.
Rules:
- Output ONLY a JSON object matching the provided schema. All text values in lowercase English.
- category: the product type in English (e.g. "sneakers", "coat", "rain jacket"); null if none (e.g. a generic gift).
- Prices are numbers. "under/以下/以內/唔超過/budget X" -> price_max. "over/以上/起" -> price_min. Ranges set both.
  Chinese numerals must be converted (一百 = 100, 兩百 = 200, 一百五 = 150). currency is an ISO 4217 code; use "CAD"
  when a price is given without a currency (蚊, 元, 块, $ count as unspecified dollars); null when there is no price.
- Negations ("no", "without", "-free", 不要, 唔要, 冇, 不含) go to exclude, never to attributes or must_have.
- audience: women / men / kids / baby / unisex, inferred from words like 女裝, 男朋友, 阿媽 (mum -> women), 細路, BB.
- occasion: e.g. "wedding", "hiking", "work", "gym", "birthday gift" (birthday + gift/送), "gift".
- language: "en", "zh" (Mandarin), "yue" (Cantonese: 嘅 唔 啲 俾 咗 冇 係 喺 嘢 蚊 啱 ...), "mixed" (English words + Chinese).
"""


def strict_schema() -> dict:
    """Schema variant accepted by strict structured-output implementations.

    OpenAI strict mode requires every property to be listed in ``required`` and
    forbids some keywords at the root; Ollama accepts it as well.
    """
    s = copy.deepcopy(SCHEMA)
    for k in ("$schema", "$id", "title", "description"):
        s.pop(k, None)
    attrs = s["properties"]["attributes"]
    attrs["required"] = list(attrs["properties"].keys())
    return s


def build_messages(text: str, fewshot: list[dict] | None = None) -> list[dict]:
    msgs = [{"role": "system", "content": SYSTEM_PROMPT}]
    for ex in (FEWSHOT if fewshot is None else fewshot):
        msgs.append({"role": "user", "content": ex["text"]})
        msgs.append({"role": "assistant", "content": json.dumps(ex["intent"], ensure_ascii=False)})
    msgs.append({"role": "user", "content": text})
    return msgs


Transport = Callable[[str, dict, dict, float], dict]


def urllib_transport(url: str, headers: dict, payload: dict, timeout: float) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (URL comes from config)
        return json.loads(resp.read().decode("utf-8"))


def extract_json(content: str) -> dict:
    """Parse model output, tolerating ```json fences and <think> blocks (Qwen3)."""
    c = re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", c, flags=re.S)
    if fence:
        c = fence.group(1).strip()
    if not c.startswith("{"):
        i, j = c.find("{"), c.rfind("}")
        if i >= 0 and j > i:
            c = c[i:j + 1]
    return json.loads(c)


def validation_error(obj) -> str | None:
    errs = sorted(_VALIDATOR.iter_errors(obj), key=lambda e: list(e.path))
    if not errs:
        return None
    return "; ".join(f"{'/'.join(map(str, e.path)) or '<root>'}: {e.message}" for e in errs[:5])


class LLMBackend:
    def __init__(self, base_url: str | None = None, model: str | None = None, api_key: str | None = None,
                 timeout: float | None = None, transport: Transport | None = None, max_retries: int = 1,
                 fallback: Callable[[str], dict] | None = parse_rules):
        self.base_url = (base_url or os.environ.get("AGENTSHELF_LLM_BASE_URL") or "http://localhost:11434/v1").rstrip("/")
        self.model = model or os.environ.get("AGENTSHELF_LLM_MODEL") or "qwen3:4b"
        self.api_key = api_key or os.environ.get("AGENTSHELF_LLM_API_KEY") or "ollama"
        self.timeout = float(timeout or os.environ.get("AGENTSHELF_LLM_TIMEOUT") or 60)
        self.transport = transport or urllib_transport
        self.max_retries = max_retries
        self.fallback = fallback
        self.last_meta: dict = {}

    def _payload(self, messages: list[dict]) -> dict:
        return {
            "model": self.model,
            "messages": messages,
            "temperature": 0,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "shopping_intent", "strict": True, "schema": strict_schema()},
            },
        }

    def _call(self, messages: list[dict]) -> tuple[str, dict]:
        url = f"{self.base_url}/chat/completions"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"}
        resp = self.transport(url, headers, self._payload(messages), self.timeout)
        content = resp["choices"][0]["message"]["content"]
        return content, resp.get("usage", {}) or {}

    def __call__(self, text: str) -> dict:
        messages = build_messages(text)
        attempts: list[dict] = []
        for attempt in range(1 + self.max_retries):
            try:
                content, usage = self._call(messages)
            except Exception as exc:  # network / HTTP / malformed envelope
                attempts.append({"error": f"request failed: {exc!r}"})
                continue
            try:
                obj = extract_json(content)
                err = validation_error(obj)
            except (json.JSONDecodeError, ValueError) as exc:
                obj, err = None, f"invalid JSON: {exc}"
            attempts.append({"error": err, "usage": usage})
            if err is None:
                self.last_meta = {"backend": "llm", "model": self.model, "attempts": attempts, "fallback": False}
                return obj
            messages = messages + [
                {"role": "assistant", "content": content},
                {"role": "user", "content": f"That output was invalid ({err}). Reply again with ONLY a JSON object "
                                            f"that matches the schema exactly."},
            ]
        self.last_meta = {"backend": "llm", "model": self.model, "attempts": attempts, "fallback": True}
        if self.fallback is None:
            raise RuntimeError(f"LLM intent parse failed: {attempts}")
        return self.fallback(text)
