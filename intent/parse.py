"""Shopping-intent parsing with pluggable backends.

    from intent.parse import parse
    parse("black 波鞋 under $100")            # rules backend (default, offline)
    parse("...", backend="llm")               # OpenAI-compatible endpoint, falls back to rules

Backend selection: explicit ``backend`` argument > env ``AGENTSHELF_INTENT_BACKEND`` > "rules".
Every result is validated against ``schema.json``.

CLI:  python -m intent.parse "我想要一對黑色波鞋，一百蚊以下，唔要皮" [--backend llm]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Callable

import jsonschema

from .rules import detect_language, parse_rules

HERE = Path(__file__).resolve().parent
SCHEMA: dict = json.loads((HERE / "schema.json").read_text(encoding="utf-8"))
_VALIDATOR = jsonschema.Draft202012Validator(SCHEMA)

Backend = Callable[[str], dict]
_BACKENDS: dict[str, Callable[[], Backend]] = {}


def register_backend(name: str, factory: Callable[[], Backend]) -> None:
    """Register a backend factory (called lazily, once per process)."""
    _BACKENDS[name] = factory
    _INSTANCES.pop(name, None)


_INSTANCES: dict[str, Backend] = {}


def _llm_factory() -> Backend:
    from .llm import LLMBackend
    return LLMBackend()


register_backend("rules", lambda: parse_rules)
register_backend("llm", _llm_factory)


def get_backend(name: str | None = None) -> Backend:
    name = name or os.environ.get("AGENTSHELF_INTENT_BACKEND") or "rules"
    if name not in _BACKENDS:
        raise ValueError(f"unknown intent backend {name!r}; available: {sorted(_BACKENDS)}")
    if name not in _INSTANCES:
        _INSTANCES[name] = _BACKENDS[name]()
    return _INSTANCES[name]


def validate(intent: dict) -> None:
    """Raise jsonschema.ValidationError if ``intent`` does not match schema.json."""
    _VALIDATOR.validate(intent)


def parse(text: str, backend: str | Backend | None = None) -> dict:
    fn = backend if callable(backend) else get_backend(backend)
    intent = fn(text)
    validate(intent)
    return intent


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Parse a shopping request into structured intent JSON.")
    ap.add_argument("text")
    ap.add_argument("--backend", default=None, help="rules (default) | llm")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(parse(args.text, args.backend), ensure_ascii=False, indent=2))
    return 0


__all__ = ["parse", "validate", "register_backend", "get_backend", "detect_language", "SCHEMA"]

if __name__ == "__main__":
    raise SystemExit(main())
