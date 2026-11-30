"""Compare ranking runs against Shopify's Catalog (B): relevance first, constraints second.

    python -m eval.compare_systems [A B C_v1 C2 ...]

Relevance (starter-60, the queries with relevance labels, data/judgments.jsonl):
  NDCG@10, P@5 (rel >= 2) and success_rel@5 (a relevant item in the top 5). Runs that rank items
  nobody judged are scored "condensed": unjudged items are removed before cutting at k (Sakai 2007),
  and judged coverage@10 is reported so you can see how much that matters.
Constraints (all 300 queries, gold intents, eval/grader.py): strict sat@5 and top-1 violation.
Every system gets a paired 95% bootstrap CI for its difference from B.

Writes eval/results/compare_systems.json.
"""

from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

from eval.constraint_eval import _jsonl, bootstrap_ci, load_pool
from eval.grader import FAIL, PASS, grade
from pipeline.common import intent_in_cad

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "runs"
DEFAULT = ["A", "B", "C_v1", "B_plus_demote", "C2_no_bm25", "C2_fusion_only", "C2"]


def ndcg10(ids: list[str], qrels: dict[str, int]) -> float:
    gains = [qrels.get(p, 0) for p in ids[:10]]
    dcg = sum(g / math.log2(i + 2) for i, g in enumerate(gains))  # linear gain, as in the rubric
    ideal = sorted(qrels.values(), reverse=True)[:10]
    idcg = sum(g / math.log2(i + 2) for i, g in enumerate(ideal))
    return dcg / idcg if idcg else 0.0


def main(argv: list[str]) -> None:
    names = argv or DEFAULT
    queries = {q["id"]: q for q in _jsonl(ROOT / "data" / "queries.jsonl")}
    qrels: dict[str, dict[str, int]] = defaultdict(dict)
    for j in _jsonl(ROOT / "data" / "judgments.jsonl"):
        qrels[j["qid"]][j["product_id"]] = j["rel"]
    runs = {n: {r["id"]: [i["product_id"] for i in r["ranked"]] for r in _jsonl(RUNS / f"{n}.jsonl")} for n in names}
    pool = load_pool()

    per: dict[str, dict[str, dict[str, float]]] = {n: {} for n in names}
    for n in names:
        for qid, q in queries.items():
            ids = runs[n].get(qid)
            if ids is None:
                continue
            row: dict[str, float] = {}
            if qid in qrels:
                qr = qrels[qid]
                judged = [p for p in ids if p in qr]
                row["coverage10"] = sum(p in qr for p in ids[:10]) / max(1, min(10, len(ids)))
                row["ndcg10"] = ndcg10(judged, qr)
                row["p5"] = sum(qr[p] >= 2 for p in judged[:5]) / 5
                row["success_rel5"] = float(any(qr[p] >= 2 for p in judged[:5]))
            gi = q.get("gold_intent")
            if gi:
                ic = intent_in_cad(gi)
                st = [grade({"product_id": p, **pool.get(p, {})}, ic)["status"] for p in ids[:5]]
                if st and any(s != "n/a" for s in st):
                    row["strict5"] = st.count(PASS) / len(st)
                    row["top1_violation"] = float(st[0] == FAIL)
            row["language"] = q.get("language")
            per[n][qid] = row

    metrics = ["ndcg10", "p5", "success_rel5", "coverage10", "strict5", "top1_violation"]
    langs = ["en", "zh", "yue", "mixed"]
    out: dict = {"systems": {}, "vs_B": {}}
    for n in names:
        out["systems"][n] = {}
        for scope in ["all"] + langs:
            rows = [r for r in per[n].values() if scope == "all" or r.get("language") == scope]
            out["systems"][n][scope] = {m: (round(float(np.mean(v)), 4) if (v := [r[m] for r in rows if m in r]) else None) for m in metrics}
        if n != "B" and "B" in per:
            out["vs_B"][n] = {}
            for m in ["ndcg10", "p5", "success_rel5", "strict5", "top1_violation"]:
                common = [q for q in per[n] if m in per[n][q] and m in per["B"].get(q, {})]
                d = np.array([per[n][q][m] - per["B"][q][m] for q in common])
                out["vs_B"][n][m] = {"diff": round(float(d.mean()), 4) if len(d) else None, "ci95": bootstrap_ci(d), "n": len(d),
                                     "wins": int((d > 0).sum()), "losses": int((d < 0).sum())}
    (ROOT / "eval" / "results" / "compare_systems.json").write_text(json.dumps(out, indent=1), encoding="utf-8")

    print(f"{'system':<16}{'NDCG@10':>8}{'P@5':>7}{'succ@5':>8}{'cov@10':>8}{'strict@5':>9}{'top1x':>7}   NDCG@10 by language (en/zh/yue/mixed)")
    for n in names:
        a = out["systems"][n]["all"]
        bl = " / ".join(f"{out['systems'][n][l]['ndcg10']:.3f}" if out["systems"][n][l]["ndcg10"] is not None else "-" for l in langs)
        print(f"{n:<16}{a['ndcg10']:>8.3f}{a['p5']:>7.3f}{a['success_rel5']:>8.3f}{a['coverage10']:>8.2f}{a['strict5']:>9.3f}{a['top1_violation']:>7.3f}   {bl}")
    print("\nvs B (paired diff, 95% CI, wins/losses):")
    for n, v in out["vs_B"].items():
        print(f"  {n:<16}" + "  ".join(f"{m} {x['diff']:+.3f} {x['ci95']} {x['wins']}/{x['losses']}" for m, x in v.items() if m in ("ndcg10", "p5", "strict5")))


if __name__ == "__main__":
    main(sys.argv[1:])
