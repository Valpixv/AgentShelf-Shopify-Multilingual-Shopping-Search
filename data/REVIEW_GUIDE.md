# Native-speaker review guide

All 200 Mandarin (`zh`), Cantonese (`yue`) and code-mixed (`mixed`) rows in `queries.jsonl` start with
`"needs_human_review": true`. The goal is to make each one sound like something a real shopper would type,
and to make sure its `gold_intent` matches what the text says.

## What to check (per row)

1. **Natural phrasing.** Would a Mandarin speaker (mainland or overseas) or a Hong Kong / Canadian
   Cantonese speaker actually type this into a shop search box or say it to a shopping agent? Fix stiff,
   machine-translated wording. Cantonese should use colloquial characters (嘅, 唔, 冇, 啲, 俾, 啱, 褸, 波鞋, 蚊).
2. **Language label.** `zh` = Mandarin (Simplified or Traditional); `yue` = Cantonese; `mixed` = Chinese plus
   English words (brand names, size codes like `XL`/`3T` and `SPF` alone do not make a row `mixed`).
   If you change the label, change it in **both** `language` and `gold_intent.language`.
3. **Gold intent matches the text.** Every constraint in the text should be in the intent, and nothing should
   be in the intent that the text does not say:
   - `category`: lowercase English noun (`sneakers`, `rain jacket`, `throw blanket`).
   - `attributes.color / size / material / style`: English, lowercase except size codes (`M`, `XL`, `3T`).
     Shoe and clothing sizes are kept as written (`37`, `9.5`, `120`). Use `null` when absent.
   - `price_min` / `price_max`: numbers only. "以下 / 以內 / under" → `price_max`; "50到100 / 50 至 80" → both.
   - `currency`: ISO code. `$`, 蚊, 块, 刀, 元 with no country → `CAD`. 加币/加元 → `CAD`, 港幣/港紙 → `HKD`,
     USD/美金 → `USD`, 人民币/RMB → `CNY`. `null` when there is no price.
   - `audience`: `women`, `men`, `kids`, `baby`, `unisex` or `null`. 女裝/女款 → women; 男仔/女童/細路 → kids;
     BB/婴儿 → baby; 男女同款 → unisex. Gifts take the recipient's audience (送俾阿媽 → women).
   - `occasion`: lowercase English (`wedding`, `birthday gift`, `hiking`, `christmas`, `work`, `winter`).
   - `must_have`: required features (`waterproof`, `pockets`, `non-slip`).
   - `exclude`: what the shopper does **not** want (唔要 / 不要 / 冇 / 无 / without / no / not → `["leather"]`).
4. **Tags must agree with the gold intent** (the validator enforces this):
   `has_price` ⇔ a price is set, `has_negation` ⇔ `exclude` is non-empty, `has_occasion` ⇔ `occasion` is set,
   `has_size` ⇔ `attributes.size` is set, `code_mixed` ⇔ `language == "mixed"`.
5. **Translated rows** (`source: "translated"`) keep the `esci_query_id` of the English query they came from.
   If you rewrite one so it no longer means the same thing, set `source` to `"original"` and `esci_query_id` to `null`.

## How to edit

- Open `data/queries.jsonl` in an editor that saves **UTF-8** (VS Code is fine). One JSON object per line;
  do not wrap lines or reorder keys unnecessarily. Do not change `id`s.
- When a row is correct (after any fixes), set `"needs_human_review": false`.
- If a row is unfixable, leave it `true` and add nothing else; note the id in your PR description.
- `data/starter60.jsonl` is a copy of 60 rows. If you edit one of those ids, make the same edit there
  (the validator fails if the two copies differ).

## Before you commit

```bash
python data/validate.py
```

It must print `OK` for both files and exit 0. The summary table's `review` column shows how many rows
still need review per language.
