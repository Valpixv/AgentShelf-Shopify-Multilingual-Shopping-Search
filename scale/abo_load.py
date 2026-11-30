"""Load Amazon Berkeley Objects (ABO) listings metadata into a flat JSONL of item texts.

Download (done once, ~83 MB, kept in agentshelf/.cache/ which is gitignored):
    curl -o .cache/abo_raw/abo-listings.tar \
        https://amazon-berkeley-objects.s3.amazonaws.com/archives/abo-listings.tar
    tar xf .cache/abo_raw/abo-listings.tar -C .cache/abo_raw

Output: .cache/scale/abo_items.jsonl, one row per listing:
    {"idx", "item_id", "lang", "name", "product_type", "country", "text"}
`text` is what gets embedded: the item name in the listing's own language, plus the
first bullet point in that language when present (truncated by the tokenizer later).
"""
from __future__ import annotations

import argparse
import collections
import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / ".cache" / "abo_raw" / "listings" / "metadata"
OUT = ROOT / ".cache" / "scale" / "abo_items.jsonl"


def _pick(field: list[dict] | None, lang: str | None) -> str | None:
    if not field:
        return None
    if lang:
        for f in field:
            if f.get("language_tag") == lang:
                return str(f.get("value", "")).strip() or None
    return str(field[0].get("value", "")).strip() or None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, default=RAW)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()

    args.out.parent.mkdir(parents=True, exist_ok=True)
    langs: collections.Counter[str] = collections.Counter()
    n = skipped = 0
    with args.out.open("w", encoding="utf-8") as out:
        for gz in sorted(args.raw.glob("listings_*.json.gz")):
            with gzip.open(gz, "rt", encoding="utf-8") as f:
                for line in f:
                    rec = json.loads(line)
                    names = rec.get("item_name") or []
                    if not names:
                        skipped += 1
                        continue
                    lang = names[0].get("language_tag") or "unk"
                    name = _pick(names, lang)
                    if not name:
                        skipped += 1
                        continue
                    bullet = _pick(rec.get("bullet_point"), lang)
                    ptype = _pick(rec.get("product_type"), None) or ""
                    text = name if not bullet else f"{name}. {bullet}"
                    out.write(json.dumps({
                        "idx": n, "item_id": rec["item_id"], "lang": lang, "name": name,
                        "product_type": ptype, "country": rec.get("country"), "text": text,
                    }, ensure_ascii=False) + "\n")
                    langs[lang] += 1
                    n += 1
    print(f"wrote {n} items to {args.out} (skipped {skipped} without item_name)")
    print("languages:", langs.most_common(20))
    (args.out.parent / "abo_stats.json").write_text(json.dumps(
        {"items": n, "skipped_no_name": skipped, "languages": dict(langs.most_common())}, indent=2))


if __name__ == "__main__":
    main()
