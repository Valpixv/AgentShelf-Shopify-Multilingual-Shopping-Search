"""Constraint evaluation v2: grade A/B/C with the independent grader against the gold intents.

    python -m eval.constraint_eval

For every query (data/queries.jsonl, gold intent written by hand) and system, the top results in
data/runs/{A,B,C}.jsonl are looked up in the full candidate pools (title, description, options)
and graded constraint by constraint (pass / fail / unknown; see eval/grader.py).

Metrics, all at top 5:
  strict_sat@5       share of results that pass every checkable constraint (unknown = not met)
  lenient_sat@5      share of results with no failed constraint (unknown = met)
  unknown_rate@5     share of results with at least one unknown and no fail
  success@5          query has at least one result in the top 5 that passes every constraint
  success_rel@5      ...and that result was judged relevant (rel >= 2); starter-60 queries only
  top1_violation     the top result breaks a stated constraint
Per-constraint pass/fail/unknown rates, a per-language breakdown, and paired bootstrap 95%
confidence intervals for C - B and C - A are included.

Writes eval/results/constraints_v2.json and data/runs/grades.jsonl (one row per graded item,
read by the UI so every product card shows its per-constraint verdicts).
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from eval.grader import FAIL, PASS, UNKNOWN, grade
from pipeline.common import intent_in_cad

ROOT = Path(__file__).resolve().parents[1]
DATA, RUNS = ROOT / "data", ROOT / "data" / "runs"
OUT = ROOT / "eval" / "results" / "constraints_v2.json"
SYSTEMS = ("A", "B", "C")
AT = 5
GRADE_DEPTH = 10


def _jsonl(p: Path) -> list[dict]:
    # split on "\n" only: product text can contain U+2028, which str.splitlines() would split on
    return [json.loads(l) for l in p.read_text(encoding="utf-8").split("\n") if l.strip()]


def load_pool() -> dict[str, dict]:
    """product_id -> fullest candidate record seen in either Catalog pool."""
    pool: dict[str, dict] = {}
    for f in ("candidates_B.jsonl", "candidates_C.jsonl"):
        for rec in _jsonl(RUNS / f):
            for p in rec.get("products") or []:
                cur = pool.get(p["product_id"])
                if cur is None or len(json.dumps(p)) > len(json.dumps(cur)):
                    pool[p["product_id"]] = p
    return pool


def bootstrap_ci(d: np.ndarray, n: int = 10000, seed: int = 0) -> list[float] | None:
    if len(d) < 2:
        return None
    rng = np.random.default_rng(seed)
    means = rng.choice(d, size=(n, len(d)), replace=True).mean(axis=1)
    return [round(float(np.percentile(means, 2.5)), 4), round(float(np.percentile(means, 97.5)), 4)]


def main() -> None:
    queries = {q["id"]: q for q in _jsonl(DATA / "queries.jsonl")}
    runs = {s: {r["id"]: r for r in _jsonl(RUNS / f"{s}.jsonl")} for s in SYSTEMS}
    pool = load_pool()
    rel: dict[str, dict[str, int]] = defaultdict(dict)
    if (DATA / "judgments.jsonl").exists():
        for j in _jsonl(DATA / "judgments.jsonl"):
            rel[j["qid"]][j["product_id"]] = j["rel"]

    grades_rows = []
    per_q: dict[str, dict[str, dict]] = {s: {} for s in SYSTEMS}
    cons_counts: dict[str, dict[str, dict[str, int]]] = {s: defaultdict(lambda: {PASS: 0, FAIL: 0, UNKNOWN: 0}) for s in SYSTEMS}

    for qid, q in queries.items():
        gold = q.get("gold_intent")
        if not gold or not all(qid in runs[s] for s in SYSTEMS):
            continue
        intent = intent_in_cad(gold)
        for s in SYSTEMS:
            ranked = runs[s][qid].get("ranked") or []
            verdicts = []
            for rank, item in enumerate(ranked[:GRADE_DEPTH], 1):
                prod = {**item, **pool.get(item["product_id"], {})}
                g = grade(prod, intent)
                verdicts.append(g)
                grades_rows.append({"qid": qid, "system": s, "rank": rank, "product_id": item["product_id"],
                                    "status": g["status"], "checks": g["checks"]})
                if rank <= AT:
                    for c in g["checks"]:
                        key = c["constraint"].split(":")[0] if c["constraint"].startswith("must") else (
                            "exclude" if c["constraint"].startswith("no ") else c["constraint"])
                        cons_counts[s][key][c["status"]] += 1
            top = verdicts[:AT]
            if not top or all(v["status"] == "n/a" for v in top):
                per_q[s][qid] = {"checkable": False, "language": q.get("language")}
                continue
            n = len(top)
            st = [v["status"] for v in top]
            judged = rel.get(qid, {})
            ok_items = [ranked[i]["product_id"] for i in range(n) if st[i] == PASS]
            per_q[s][qid] = {
                "checkable": True,
                "language": q.get("language"),
                "strict": st.count(PASS) / n,
                "lenient": (n - st.count(FAIL)) / n,
                "unknown": st.count(UNKNOWN) / n,
                "success": float(bool(ok_items)),
                "success_rel": (float(any(judged.get(p, 0) >= 2 for p in ok_items)) if judged else None),
                "top1_violation": float(st[0] == FAIL),
            }

    def agg(rows: list[dict], key: str) -> float | None:
        v = [r[key] for r in rows if r.get("checkable") and r.get(key) is not None]
        return round(100 * float(np.mean(v)), 1) if v else None

    metrics = ("strict", "lenient", "unknown", "success", "success_rel", "top1_violation")
    langs = sorted({r["language"] for s in SYSTEMS for r in per_q[s].values() if r.get("language")})
    summary: dict = {}
    for s in SYSTEMS:
        rows = list(per_q[s].values())
        summary[s] = {"all": {m: agg(rows, m) for m in metrics} | {"n_queries": sum(r["checkable"] for r in rows)}}
        for lang in langs:
            lr = [r for r in rows if r.get("language") == lang]
            summary[s][lang] = {m: agg(lr, m) for m in metrics} | {"n_queries": sum(r["checkable"] for r in lr)}

    diffs = {}
    for a, b in (("C", "B"), ("C", "A")):
        diffs[f"{a}-{b}"] = {}
        common = [q for q in per_q[a] if per_q[a][q].get("checkable") and per_q[b].get(q, {}).get("checkable")]
        for m in ("strict", "success", "top1_violation", "unknown"):
            d = np.array([per_q[a][q][m] - per_q[b][q][m] for q in common], dtype=float)
            diffs[f"{a}-{b}"][m] = {"mean_pp": round(100 * float(d.mean()), 1) if len(d) else None,
                                    "ci95_pp": [round(100 * x, 1) for x in (bootstrap_ci(d) or [])] or None,
                                    "n": len(d)}

    by_constraint = {s: {k: {**v, "n": sum(v.values())} for k, v in sorted(cons_counts[s].items())} for s in SYSTEMS}
    out = {
        "metric_version": 2,
        "grader": "eval/grader.py (independent of system C's filter); gold intents; prices in CAD",
        "at": AT,
        "definitions": {
            "strict": "% of top-5 results passing every checkable constraint (unknown counts as not met)",
            "lenient": "% of top-5 results with no failed constraint (unknown counts as met)",
            "unknown": "% of top-5 results with an unknown and no fail",
            "success": "% of queries with at least one top-5 result passing every constraint",
            "success_rel": "% of judged queries whose top 5 has a constraint-passing result judged relevant (rel >= 2)",
            "top1_violation": "% of queries whose top result breaks a stated constraint",
        },
        "systems": summary,
        "paired_differences": diffs,
        "by_constraint": by_constraint,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    with open(RUNS / "grades.jsonl", "w", encoding="utf-8") as f:
        for r in grades_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"{'system':<8}{'strict':>8}{'lenient':>9}{'unknown':>9}{'success':>9}{'succ+rel':>10}{'top1 viol':>11}{'n':>5}")
    for s in SYSTEMS:
        r = summary[s]["all"]
        print(f"{s:<8}{r['strict']!s:>8}{r['lenient']!s:>9}{r['unknown']!s:>9}{r['success']!s:>9}"
              f"{r['success_rel']!s:>10}{r['top1_violation']!s:>11}{r['n_queries']:>5}")
    for k, v in diffs.items():
        print(k, {m: (x["mean_pp"], x["ci95_pp"]) for m, x in v.items()})
    print(f"wrote {OUT.relative_to(ROOT)} and data/runs/grades.jsonl ({len(grades_rows)} graded items)")


if __name__ == "__main__":
    main()
