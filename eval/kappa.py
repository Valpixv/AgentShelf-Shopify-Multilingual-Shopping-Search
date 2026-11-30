"""LLM-judge vs human agreement on the 20% audit sample.

    python eval/kappa.py sample   # (re)build data/audit_sample.jsonl from data/judgments.jsonl
    python eval/kappa.py blind    # write data/audit_blind.jsonl without the LLM labels
    python eval/kappa.py [--file data/audit_sample.jsonl]   # compute agreement

The blind file keeps an `idx` so filled-in human labels can be joined back.
"""
from __future__ import annotations

import argparse
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SEED = 20261126
FRACTION = 0.2


def read_jsonl(p):
    with open(p, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def cohen_kappa(a, b, labels=(0, 1, 2, 3), weights=None):
    """Cohen's kappa; weights=None (unweighted), 'linear' or 'quadratic'."""
    n = len(a)
    if n == 0:
        raise ValueError("no pairs")
    k = len(labels)
    idx = {l: i for i, l in enumerate(labels)}
    obs = [[0.0] * k for _ in range(k)]
    for x, y in zip(a, b):
        obs[idx[x]][idx[y]] += 1
    ra = [sum(r) / n for r in obs]
    cb = [sum(obs[i][j] for i in range(k)) / n for j in range(k)]

    def w(i, j):
        if weights is None:
            return 0.0 if i == j else 1.0
        d = abs(i - j) / (k - 1)
        return d if weights == "linear" else d * d

    do = sum(w(i, j) * obs[i][j] / n for i in range(k) for j in range(k))
    de = sum(w(i, j) * ra[i] * cb[j] for i in range(k) for j in range(k))
    return 1.0 if de == 0 else 1 - do / de


def cmd_sample(_):
    js = read_jsonl(DATA / "judgments.jsonl")
    queries = {q["id"]: q for q in read_jsonl(DATA / "starter60.jsonl")}
    desc = {}
    for s in ("B", "C"):
        for r in read_jsonl(DATA / "runs" / f"candidates_{s}.jsonl"):
            for p in r["products"]:
                desc.setdefault(p["product_id"], p)
    by_q = defaultdict(list)
    for j in js:
        by_q[j["qid"]].append(j)
    rng = random.Random(SEED)
    sample = []
    for qid in sorted(by_q):  # stratified by query
        items = sorted(by_q[qid], key=lambda j: j["product_id"])
        n = max(1, round(FRACTION * len(items)))
        sample.extend(rng.sample(items, n))
    import re, html
    out = []
    for i, j in enumerate(sample):
        p = desc.get(j["product_id"], {})
        q = queries[j["qid"]]
        d = html.unescape(re.sub(r"<[^>]+>", " ", p.get("description") or ""))
        d = re.sub(r"\s+", " ", d).strip()[:300]
        out.append({
            "idx": i, "qid": j["qid"], "query": q["text"], "language": q["language"],
            "gold_intent": q["gold_intent"], "product_id": j["product_id"],
            "title": p.get("title"), "description": d, "price_cad": p.get("price_cad"),
            "shop": p.get("shop"), "llm_rel": j["rel"], "llm_note": j["note"],
            "human_rel": None, "human_note": "",
        })
    with open(DATA / "audit_sample.jsonl", "w", encoding="utf-8") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(out)} audit rows ({len(out)/len(js):.1%} of {len(js)})")


def cmd_blind(_):
    rows = read_jsonl(DATA / "audit_sample.jsonl")
    with open(DATA / "audit_blind.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            r = {k: v for k, v in r.items() if k not in ("llm_rel", "llm_note")}
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote data/audit_blind.jsonl ({len(rows)} rows)")


def cmd_kappa(args):
    rows = read_jsonl(Path(args.file))
    llm = {r["idx"]: r["llm_rel"] for r in read_jsonl(DATA / "audit_sample.jsonl")}
    pairs = [(llm[r["idx"]], int(r["human_rel"])) for r in rows if r.get("human_rel") is not None]
    if not pairs:
        print("no human labels yet: fill `human_rel` (0-3) in", args.file)
        return
    a, b = zip(*pairs)
    res = {
        "n": len(pairs),
        "raw_agreement": round(sum(x == y for x, y in pairs) / len(pairs), 4),
        "kappa_unweighted": round(cohen_kappa(a, b), 4),
        "kappa_quadratic": round(cohen_kappa(a, b, weights="quadratic"), 4),
        "kappa_binary_rel>=2": round(cohen_kappa([int(x >= 2) for x in a], [int(y >= 2) for y in b], labels=(0, 1)), 4),
        "confusion_llm_x_human": {f"{x}->{y}": c for (x, y), c in sorted(Counter(pairs).items())},
    }
    print(json.dumps(res, indent=2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="kappa", choices=["sample", "blind", "kappa"])
    ap.add_argument("--file", default=str(DATA / "audit_sample.jsonl"))
    a = ap.parse_args()
    {"sample": cmd_sample, "blind": cmd_blind, "kappa": cmd_kappa}[a.cmd](a)


if __name__ == "__main__":
    main()
