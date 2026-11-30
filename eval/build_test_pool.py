"""Blind judging pool for the locked test queries (built only after C3 was frozen).

    python -m eval.build_test_pool [runs...]   -> data/test_pool_blind.txt + data/test_pool_key.json

Pool = union of the top 10 of every listed run for each locked test query, minus anything already
judged. Items are shuffled per query; the file shows no system names or ranks.
"""

from __future__ import annotations

import html
import json
import random
import re
import sys
from collections import defaultdict

from eval.constraint_eval import ROOT, RUNS, _jsonl, load_pool

DEFAULT = ["A", "B", "C_v1", "C2", "C3"]


def main(names: list[str]) -> None:
    names = names or DEFAULT
    split = json.loads((ROOT / "data" / "eval_split.json").read_text())
    test = split["test_locked"]
    qs = {q["id"]: q for q in _jsonl(ROOT / "data" / "queries.jsonl")}
    judged = defaultdict(set)
    for j in _jsonl(ROOT / "data" / "judgments.jsonl"):
        judged[j["qid"]].add(j["product_id"])
    pool = load_pool()
    for r in _jsonl(RUNS / "candidates_R.jsonl"):
        for p in r.get("products") or []:
            pool.setdefault(p["product_id"], p)
    need = defaultdict(set)
    for n in names:
        for r in _jsonl(RUNS / f"{n}.jsonl"):
            if r["id"] in test:
                for i in r["ranked"][:10]:
                    if i["product_id"] not in judged[r["id"]]:
                        need[r["id"]].add(i["product_id"])
    rng = random.Random(777)
    key, lines = {}, []
    for qid in sorted(need):
        q, gi = qs[qid], qs[qid]["gold_intent"]
        flat = {k: v for k, v in gi.items() if v not in (None, [], {}) and k != "attributes"} | {
            k: v for k, v in (gi.get("attributes") or {}).items() if v}
        lines.append(f"\n### {qid} | {q['text']}\nINTENT: {json.dumps(flat, ensure_ascii=False)}")
        items = sorted(need[qid])
        rng.shuffle(items)
        for k, pid in enumerate(items, 1):
            p = pool.get(pid, {})
            bid = f"{qid}.{k}"
            key[bid] = pid
            d = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", p.get("description") or "")))[:180]
            pc = p.get("price_cad")
            price = f"{pc:.2f} CAD" if pc is not None else f"UNKNOWN-CAD ({p.get('price')} {p.get('currency')})"
            opts = "; ".join(f"{o.get('name')}: {','.join(map(str, (o.get('values') or [])[:6]))}" for o in (p.get("options") or [])[:2])
            lines.append(f"[{bid}] {(p.get('title') or '')[:100]} | {price} | {d} | {opts}")
    (ROOT / "data" / "test_pool_blind.txt").write_text("\n".join(lines), encoding="utf-8")
    (ROOT / "data" / "test_pool_key.json").write_text(json.dumps(key, indent=0), encoding="utf-8")
    print(f"{len(key)} items for {len(need)} locked test queries")


if __name__ == "__main__":
    main(sys.argv[1:])
