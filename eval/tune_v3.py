"""Phase 3/4: choose Catalog+ v3 fusion weights on the DEV queries only, then write runs for all 300.

    python -m eval.tune_v3

Grid (coarse on purpose; 60 dev queries can't support fine tuning):
  B, I in {0.6, 1.0}; R in {0, 0.6, 1.0} (non-English only); T in {0, 0.4}; E in {0, 0.4, 0.8};
  fail_penalty in {inf (hard), 1.0 (soft), 0 (none)}.
Objective: mean condensed NDCG@10 on dev queries of that language group (English vs non-English).
The locked test queries (data/eval_split.json) are never scored here.
Writes data/runs/C3.jsonl (+ ablations) and eval/results/tune_v3.json.
"""

from __future__ import annotations

import itertools
import json
import math
from collections import defaultdict

import numpy as np

from eval.compare_systems import ndcg10
from eval.constraint_eval import _jsonl
from pipeline.common import RUNS, TOP_K, ranked_item, write_jsonl
from pipeline.ranker import Embedder, Weights, rank

ROOT = RUNS.parents[1]


def load():
    qs = {q["id"]: q for q in _jsonl(ROOT / "data" / "queries.jsonl")}
    B = {r["id"]: r for r in _jsonl(RUNS / "candidates_B.jsonl")}
    C = {r["id"]: r for r in _jsonl(RUNS / "candidates_C.jsonl")}
    R = {r["id"]: r for r in _jsonl(RUNS / "candidates_R.jsonl")} if (RUNS / "candidates_R.jsonl").exists() else {}
    rw = json.loads((RUNS / "rewrites.json").read_text(encoding="utf-8"))
    split = json.loads((ROOT / "data" / "eval_split.json").read_text())
    qrels: dict[str, dict[str, int]] = defaultdict(dict)
    for j in _jsonl(ROOT / "data" / "judgments.jsonl"):
        qrels[j["qid"]][j["product_id"]] = j["rel"]
    return qs, B, C, R, rw, split, qrels


def lists_for(qid, B, C, R):
    return {"B": B.get(qid, {}).get("products") or [], "I": C.get(qid, {}).get("products") or [],
            "R": R.get(qid, {}).get("products") or []}


def main() -> None:
    qs, B, C, R, rw, split, qrels = load()
    emb = Embedder()
    # embed every candidate once, and every query
    allc = {c["product_id"]: c for src in (B, C, R) for rec in src.values() for c in rec.get("products") or []}
    emb.passages(list(allc.values()))
    qvec = {qid: emb.query(q["text"]) for qid, q in qs.items()}

    dev = [q for q in split["dev"] if q in qrels]
    groups = {"en": [q for q in dev if qs[q]["language"] == "en"], "non_en": [q for q in dev if qs[q]["language"] != "en"]}
    grid = list(itertools.product([0.6, 1.0], [0.6, 1.0], [0.0, 0.6, 1.0], [0.0, 0.4], [0.0, 0.4, 0.8], [math.inf, 1.0, 0.0]))
    results = {}
    best: dict[str, Weights] = {}
    for g, qids in groups.items():
        scored = []
        for b, i, r, t, e, fp in grid:
            if g == "en" and r:
                continue
            w = Weights(B=b, I=i, R=r, T=t, E=e, fail_penalty=fp)
            vals = []
            for qid in qids:
                ranked, _ = rank(qs[qid]["text"], rw.get(qid, qs[qid]["text"]), lists_for(qid, B, C, R),
                                 C[qid].get("parsed_intent"), w, emb, qvec[qid])
                qr = qrels[qid]
                vals.append(ndcg10([c["product_id"] for c in ranked if c["product_id"] in qr], qr))
            scored.append((float(np.mean(vals)), w))
        scored.sort(key=lambda x: -x[0])
        best[g] = scored[0][1]
        results[g] = {"n_dev": len(qids), "top5": [{"ndcg": round(s, 4), **w.as_dict()} for s, w in scored[:5]],
                      "c2_like": next(round(s, 4) for s, w in scored if (w.B, w.I, w.R, w.T, w.E, w.fail_penalty) ==
                                      ((1.0, 0.6, 0.0, 0.4, 0.0, math.inf) if g == "en" else (0.6, 1.0, 0.0, 0.4, 0.0, math.inf)))}
        print(g, results[g]["top5"][:3], "C2-like:", results[g]["c2_like"])
    emb.save()

    def write(name: str, wmap: dict[str, Weights]) -> None:
        rows = []
        for qid, q in qs.items():
            g = "en" if q["language"] == "en" else "non_en"
            ranked, st = rank(q["text"], rw.get(qid, q["text"]), lists_for(qid, B, C, R), C.get(qid, {}).get("parsed_intent"),
                              wmap[g], emb, qvec[qid])
            rows.append({"id": qid, "system": name, "rewrite": rw.get(qid),
                         "ranked": [ranked_item(c, c["_score"]) | {"constraint": st[k]} for k, c in enumerate(ranked[:TOP_K])],
                         "weights": wmap[g].as_dict()})
        write_jsonl(RUNS / f"{name}.jsonl", rows)

    write("C3", best)
    # ablations of the chosen config (one signal off at a time, non-English group)
    for name, change in {"C3_noR": {"R": 0.0}, "C3_noE": {"E": 0.0}, "C3_noT": {"T": 0.0}}.items():
        write(name, {g: Weights(**{**w.__dict__, **change}) for g, w in best.items()})
    (ROOT / "eval" / "results" / "tune_v3.json").write_text(
        json.dumps({"chosen": {g: w.as_dict() for g, w in best.items()}, "grid": results}, indent=1), encoding="utf-8")
    print("chosen:", {g: w.as_dict() for g, w in best.items()})


if __name__ == "__main__":
    main()
