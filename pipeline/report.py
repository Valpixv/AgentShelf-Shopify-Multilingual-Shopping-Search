"""Automatic metrics: constraint-satisfaction @5 and per-stage latency.

Constraint satisfaction uses the **gold** intent of each query (``data/queries.jsonl``),
``intent.normalize.satisfies`` and CAD prices (``pipeline.fx``). Only queries whose gold
intent has at least one hard constraint (price, colour, material, size, exclusion) count.
Each top-5 item is ``pass``, ``fail`` or ``unverifiable`` (no check failed, but one could
not be checked: unknown currency / no price, or no size list). Reported rates:

* ``csr_strict``     = pass / all judged items (unverifiable counts as not satisfied)
* ``csr_verifiable`` = pass / (pass + fail)   (unverifiable items left out)
* ``query_all5``     = share of queries whose returned top-5 items all pass

    python -m pipeline.report
"""

from __future__ import annotations

import json
import statistics
from collections import defaultdict

from .common import RUNS, check, has_hard_constraints, intent_in_cad, load_queries, read_jsonl

SYSTEMS = ("A", "B", "C")
LANGS = ("en", "zh", "yue", "mixed")
AT = 5


def _pct(n: int, d: int) -> float | None:
    return None if d == 0 else round(100.0 * n / d, 1)


def _summ(cells: list[dict]) -> dict:
    p = sum(c["pass"] for c in cells)
    f = sum(c["fail"] for c in cells)
    u = sum(c["unverifiable"] for c in cells)
    return {"queries": len(cells), "items": p + f + u, "pass": p, "fail": f, "unverifiable": u,
            "csr_strict": _pct(p, p + f + u), "csr_verifiable": _pct(p, p + f),
            "query_all5": _pct(sum(1 for c in cells if c["items"] and c["pass"] == c["items"]), len(cells)),
            "empty_results": sum(1 for c in cells if c["items"] == 0)}


def constraint_report() -> dict:
    queries = load_queries()
    pools: dict[str, dict] = defaultdict(dict)       # qid -> product_id -> candidate (full record)
    for s in ("B", "C"):
        for r in read_jsonl(RUNS / f"candidates_{s}.jsonl"):
            for c in r.get("products") or []:
                pools[r["id"]].setdefault(c["product_id"], c)
    runs = {s: {r["id"]: r for r in read_jsonl(RUNS / f"{s}.jsonl")} for s in SYSTEMS}

    per_query: dict[str, dict[str, dict]] = {s: {} for s in SYSTEMS}
    for q in queries:
        gold = q["gold_intent"]
        if not has_hard_constraints(gold):
            continue
        ic = intent_in_cad(gold)
        for s in SYSTEMS:
            cell = {"pass": 0, "fail": 0, "unverifiable": 0, "items": 0}
            for it in runs[s].get(q["id"], {}).get("ranked", [])[:AT]:
                cell[check(pools[q["id"]].get(it["product_id"], it), ic)] += 1
                cell["items"] += 1
            per_query[s][q["id"]] = cell

    qmeta = {q["id"]: q for q in queries}
    out: dict = {"metric": f"constraint satisfaction @{AT} vs gold intent (CAD prices)",
                 "n_queries_total": len(queries),
                 "n_queries_with_constraints": len(per_query["A"]),
                 "systems": {}}
    for s in SYSTEMS:
        cells = per_query[s]
        by_lang = {lg: _summ([c for qid, c in cells.items() if qmeta[qid]["language"] == lg]) for lg in LANGS}
        by_tag = {}
        for tag in ("has_price", "has_negation", "code_mixed", "has_size"):
            by_tag[tag] = _summ([c for qid, c in cells.items() if (qmeta[qid].get("tags") or {}).get(tag)])
        out["systems"][s] = {"overall": _summ(list(cells.values())), "by_language": by_lang, "by_tag": by_tag}
    out["per_query"] = per_query
    return out


def _pctl(xs: list[float], p: float) -> float | None:
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    k = (len(xs) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return round(xs[lo] + (xs[hi] - xs[lo]) * (k - lo), 2)


def latency_report() -> dict:
    out = {}
    for s in SYSTEMS:
        stages: dict[str, list[float]] = defaultdict(list)
        for r in read_jsonl(RUNS / f"{s}.jsonl"):
            for k, v in (r.get("latency_ms") or {}).items():
                if v is not None:
                    stages[k].append(float(v))
        out[s] = {k: {"n": len(v), "p50": _pctl(v, 0.5), "p95": _pctl(v, 0.95),
                      "mean": round(statistics.fmean(v), 2)} for k, v in stages.items()}
    return out


def _fmt(x) -> str:
    return "  -  " if x is None else f"{x:5.1f}"


def print_tables(cr: dict, lat: dict) -> None:
    print(f"\nConstraint satisfaction @{AT} (gold intents, CAD prices); "
          f"{cr['n_queries_with_constraints']}/{cr['n_queries_total']} queries have hard constraints")
    print("csr_strict % (pass / all) | csr_verifiable % (pass / verifiable) | unverifiable items")
    hdr = f"{'sys':<4}{'slice':<10}{'n_q':>5}{'items':>7}{'strict%':>9}{'verif%':>8}{'all5%':>7}{'unver':>7}{'empty':>7}"
    print(hdr)
    print("-" * len(hdr))
    for s in SYSTEMS:
        sy = cr["systems"][s]
        for name, d in [("overall", sy["overall"])] + list(sy["by_language"].items()):
            print(f"{s:<4}{name:<10}{d['queries']:>5}{d['items']:>7}{_fmt(d['csr_strict']):>9}"
                  f"{_fmt(d['csr_verifiable']):>8}{_fmt(d['query_all5']):>7}{d['unverifiable']:>7}{d['empty_results']:>7}")
        print()
    print("Latency per stage (ms): p50 / p95")
    for s in SYSTEMS:
        parts = [f"{k}={v['p50']}/{v['p95']}" for k, v in lat[s].items()]
        print(f"  {s}: " + "  ".join(parts))


def main() -> int:
    cr = constraint_report()
    lat = latency_report()
    (RUNS / "constraint_report.json").write_text(json.dumps(cr, indent=2, ensure_ascii=False), encoding="utf-8")
    (RUNS / "latency_report.json").write_text(json.dumps(lat, indent=2), encoding="utf-8")
    print_tables(cr, lat)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
