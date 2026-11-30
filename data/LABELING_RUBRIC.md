# AgentShelf relevance labelling rubric

Graded relevance on a 0–3 scale, modelled on the Amazon ESCI labels
(Exact / Substitute / Complement / Irrelevant). One label per
(query, product) pair. Judge the product against **what the shopper asked
for**: read the query text and the gold intent (`data/queries.jsonl`,
`gold_intent`). For Mandarin, Cantonese and code-mixed queries, the gold
intent is the English reading of the request; use both.

| Label | Name | Meaning |
|---|---|---|
| **3** | Exact | Right product type (category) **and** every stated constraint is met: brand / `must_have`, colour, size, material, style, audience, occasion, price range, and no `exclude` term. |
| **2** | Substitute | Right product type, but a **minor** attribute is off or cannot be confirmed: a different shade, a near style, an unstated-but-plausible size, a missing non-essential detail, or a price that is only slightly over (≤ ~15%). A shopper might still buy it. |
| **1** | Complement / partial | Related but not what was asked: an accessory or part for the item (a case for a phone, insoles for shoes), a neighbouring category (hoodie for "jacket"), **or** the right type that violates a key constraint (wrong brand when a brand was required, the excluded colour/material, clearly outside the price range, wrong audience such as kids vs. adults). |
| **0** | Irrelevant | Unrelated to the request, or a listing that is not a real product for the shopper (gift cards, shipping protection, samples, placeholders). |

## Decision rules

1. **Category first.** Wrong product type is at most 1 (if related) or 0.
2. **Key vs. minor constraints.** A constraint is *key* when the shopper made
   it explicit and it changes what they would buy: brand / `must_have`,
   `exclude` (negation), price limits, audience (men/women/kids/pets), and
   size when stated. Violating a key constraint caps the label at **1**.
   Colour, material, style and occasion are *key* when they are the point of
   the query (e.g. "red dress", "leather wallet") and *minor* when they are
   loose qualifiers ("comfy", "cute").
3. **Price is judged on `price_cad`** (the CAD-converted price), against the
   gold `price_min` / `price_max` in CAD. A price within about 15% over the
   limit is a minor miss (2 at most); further over is a key violation (1).
4. **Unknown currency** (`price_cad` is null, shown as `UNKNOWN-CAD`): judge
   on everything else as if price were satisfied, cap at **2** if the query had
   a price constraint (we cannot confirm it), and say so in the note
   (`price unknown`).
5. **Unverifiable attributes.** If the title/description neither confirms nor
   contradicts an attribute (e.g. size availability), do not penalise below 2
   for that reason alone; an Exact (3) needs the stated attributes to be
   visible or strongly implied.
6. **Bundles / multipacks** of the right item count as the item. Product
   *parts* or *accessories* are 1.
7. **Language of the listing does not matter**; a Chinese query can be fully
   satisfied by an English listing.
8. **Judge blind.** The judge sees the query, gold intent, title, a short
   description (≤ 300 characters), CAD price and shop, in a shuffled order
   with no system names and no rank positions.
9. **Notes** are short (≤ ~12 words) and name the deciding reason
   (`wrong brand`, `over budget 52 CAD`, `accessory`, `excluded colour`).

`rel >= 2` counts as **relevant** for Recall, MRR and Precision. NDCG uses
the graded label as linear gain.

## Conventions applied during the first pass

- Standard apparel sizes (S, M, 14, 3XL, kids sizes) are treated as available unless the listing excludes them, for example "9–14 ans" for a size-6 request. Baby or toddler listings for a size-120 child are capped at 2.
- "Free shipping" cannot be verified from a listing, so it caps the label at 2.
- An exclusion that the listing cannot confirm caps the label at 2. Examples: "not high-waisted" when the rise isn't stated, "no train" when it isn't mentioned, "silicone-free" when it isn't stated. If the listing states the excluded attribute, the label is 1.
- A colour combination ("black and white") scores 2 when the item is solid in only one of the colours.
- Gold-plated, PVD-coated, "gold finish" or "gold-tone" items count as plated when the query excludes plated items.

## How the labels were produced

`data/judgments.jsonl` was labelled by Claude (an LLM) as a first pass, using
this rubric, on the blind pool built by `python eval/benchmark.py pool`
(union of the top-10 results of systems A, B and C for each of the 60
starter queries, deduplicated by `product_id`, shuffled per query with a fixed
seed). Fields: `qid`, `product_id`, `rel` (0–3), `judge` (`"claude"`), `note`.
These are **LLM labels pending human audit**.

## Human audit (20%) and agreement

`data/audit_sample.jsonl` holds a random 20% of the judgments (stratified by
query, seed fixed). Each line has the query text, gold intent, product title,
short description, CAD price, the LLM label and an empty `human_rel` field.

1. Open `data/audit_sample.jsonl`. For each line, **cover the `llm_rel` and
   `llm_note` columns** (or work from the blind copy produced by
   `python eval/kappa.py blind`, which writes `data/audit_blind.jsonl`
   without the LLM label) and assign your own 0–3 label using this rubric.
   Write it into `human_rel` (integer). Leave `human_note` for anything
   surprising.
2. Run `python eval/kappa.py` (reads `data/audit_sample.jsonl`, or
   `--file data/audit_blind.jsonl` after filling the blind copy). It reports:
   - **Cohen's κ (unweighted)** on the four grades,
   - **quadratic-weighted κ** (the usual choice for ordinal grades: a 3-vs-2
     disagreement costs less than 3-vs-0),
   - **binary κ** on relevant (≥2) vs. not, which is what Recall/MRR/P@5 use,
   - raw agreement and the confusion matrix.
3. Interpreting κ (Landis & Koch): < 0.20 slight, 0.21–0.40 fair,
   0.41–0.60 moderate, 0.61–0.80 substantial, > 0.80 almost perfect. If the
   weighted κ is below ~0.6, revise the rubric where the confusion matrix
   shows systematic disagreement, re-label, and re-run the benchmark.

Cohen's κ = (p_o − p_e) / (1 − p_e), where p_o is observed agreement and
p_e is the agreement expected by chance from each rater's label marginals.
