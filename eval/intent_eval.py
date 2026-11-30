"""Field-level intent-parse evaluation (precision / recall / F1), overall and per language.

Usage (from the ``agentshelf/`` directory):

    python eval/intent_eval.py                                   # data/queries.jsonl if present, else fixtures
    python eval/intent_eval.py --queries intent/tests/fixtures.jsonl --backend rules --out results/intent_rules.json

Input: JSONL, one object per line with ``text``, ``language`` (or ``lang``) and
``gold_intent`` (or ``intent_gold``) following intent/schema.json.

Scoring, per field:
  * scalar fields (category, color, size, material, style, currency, audience, occasion, language):
    lower-cased exact match. A non-null prediction that is wrong is a FP; a non-null gold
    that is not matched is a FN (so a wrong value counts as both). null == null is ignored.
  * price_min / price_max: correct when within ±1% of gold.
  * list fields (must_have, exclude): set-based, element-wise TP / FP / FN.
Micro-averaged P/R/F1 is reported per field and over all fields; plus exact-match rate
(every field correct) and per-query errors in the JSON output.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from intent.parse import get_backend, validate  # noqa: E402

SCALAR_FIELDS = ["category", "color", "size", "material", "style", "currency", "audience", "occasion", "language"]
PRICE_FIELDS = ["price_min", "price_max"]
LIST_FIELDS = ["must_have", "exclude"]
ALL_FIELDS = SCALAR_FIELDS[:-1] + PRICE_FIELDS + LIST_FIELDS + ["language"]
ATTR_FIELDS = {"color", "size", "material", "style"}
LANGS = ["en", "zh", "yue", "mixed"]


def _get(intent: dict, field: str):
    if field in ATTR_FIELDS:
        return (intent.get("attributes") or {}).get(field)
    return intent.get(field)


def _norm(v):
    if isinstance(v, str):
        v = v.strip().lower()
        return v or None
    return v


def score_field(field: str, pred: dict, gold: dict) -> tuple[int, int, int]:
    """Return (tp, fp, fn) for one field of one query."""
    p, g = _get(pred, field), _get(gold, field)
    if field in LIST_FIELDS:
        ps = {_norm(x) for x in (p or []) if _norm(x)}
        gs = {_norm(x) for x in (g or []) if _norm(x)}
        return len(ps & gs), len(ps - gs), len(gs - ps)
    if field in PRICE_FIELDS:
        if p is None and g is None:
            return 0, 0, 0
        if p is not None and g is not None and abs(float(p) - float(g)) <= 0.01 * abs(float(g)):
            return 1, 0, 0
        return 0, int(p is not None), int(g is not None)
    p, g = _norm(p), _norm(g)
    if p is None and g is None:
        return 0, 0, 0
    if p == g:
        return 1, 0, 0
    return 0, int(p is not None), int(g is not None)


def prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f = 2 * p * r / (p + r) if p is not None and r is not None and (p + r) else (0.0 if (p == 0 or r == 0) else None)
    return {"precision": p, "recall": r, "f1": f, "tp": tp, "fp": fp, "fn": fn}


def load_queries(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8-sig") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            gold = r.get("gold_intent") or r.get("intent_gold")
            if gold is None:
                raise ValueError(f"{path}:{i}: missing gold_intent")
            lang = r.get("language") or r.get("lang") or gold.get("language")
            rows.append({"id": r.get("id", f"q{i}"), "text": r["text"], "language": lang, "gold": gold})
    return rows


def evaluate(rows: list[dict], backend_name: str = "rules") -> dict:
    backend = get_backend(backend_name)
    counts: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(lambda: [0, 0, 0]))
    exact: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    per_query = []
    latencies = []
    schema_failures = 0
    for r in rows:
        t0 = time.perf_counter()
        pred = backend(r["text"])
        latencies.append((time.perf_counter() - t0) * 1000)
        try:
            validate(pred)
        except Exception:
            schema_failures += 1
        errors = {}
        all_ok = True
        for field in ALL_FIELDS:
            tp, fp, fn = score_field(field, pred, r["gold"])
            for bucket in (r["language"], "all"):
                c = counts[bucket][field]
                c[0] += tp; c[1] += fp; c[2] += fn
            if fp or fn:
                all_ok = False
                errors[field] = {"pred": _get(pred, field), "gold": _get(r["gold"], field)}
        for bucket in (r["language"], "all"):
            exact[bucket][0] += int(all_ok)
            exact[bucket][1] += 1
        per_query.append({"id": r["id"], "language": r["language"], "text": r["text"], "pred": pred,
                          "errors": errors})

    report: dict = {"backend": backend_name, "n_queries": len(rows), "schema_failures": schema_failures,
                    "latency_ms": _lat(latencies), "by_language": {}, "per_query": per_query}
    for bucket in ["all"] + [l for l in LANGS if l in counts] + sorted(set(counts) - set(LANGS) - {"all"}):
        fields = {f: prf(*counts[bucket][f]) for f in ALL_FIELDS}
        tot = [sum(counts[bucket][f][k] for f in ALL_FIELDS) for k in range(3)]
        report["by_language"][bucket] = {
            "n": exact[bucket][1],
            "micro": prf(*tot),
            "exact_match": exact[bucket][0] / exact[bucket][1] if exact[bucket][1] else None,
            "fields": fields,
        }
    return report


def _lat(xs: list[float]) -> dict:
    if not xs:
        return {}
    s = sorted(xs)
    return {"p50": s[len(s) // 2], "p95": s[min(len(s) - 1, int(0.95 * len(s)))], "mean": sum(s) / len(s)}


def _fmt(x) -> str:
    return "  -  " if x is None else f"{x:5.2f}"


def format_table(report: dict) -> str:
    langs = list(report["by_language"].keys())
    lines = [f"Intent parse eval - backend={report['backend']}  n={report['n_queries']}  "
             f"schema_failures={report['schema_failures']}"]
    head = f"{'field':<11}" + "".join(f"{l + ' F1':>10}" for l in langs)
    lines += [head, "-" * len(head)]
    for f in ALL_FIELDS:
        lines.append(f"{f:<11}" + "".join(f"{_fmt(report['by_language'][l]['fields'][f]['f1']):>10}" for l in langs))
    lines.append("-" * len(head))
    for key, label in (("precision", "micro P"), ("recall", "micro R"), ("f1", "micro F1")):
        lines.append(f"{label:<11}" + "".join(f"{_fmt(report['by_language'][l]['micro'][key]):>10}" for l in langs))
    lines.append(f"{'exact':<11}" + "".join(f"{_fmt(report['by_language'][l]['exact_match']):>10}" for l in langs))
    lines.append(f"{'n':<11}" + "".join(f"{report['by_language'][l]['n']:>10}" for l in langs))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    default_q = ROOT / "data" / "queries.jsonl"
    if not default_q.exists():
        default_q = ROOT / "intent" / "tests" / "fixtures.jsonl"
    ap.add_argument("--queries", type=Path, default=default_q)
    ap.add_argument("--backend", default="rules")
    ap.add_argument("--out", type=Path, default=None,
                    help="JSON report path (default: eval/results/intent_<backend>_<queries-stem>.json)")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    rows = load_queries(args.queries)
    report = evaluate(rows, args.backend)
    report["queries_file"] = str(args.queries)
    print(format_table(report))
    out = args.out or ROOT / "eval" / "results" / f"intent_{args.backend}_{args.queries.stem}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
