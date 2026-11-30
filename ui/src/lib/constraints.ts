import type { ConstraintResult, Intent, RankedItem } from "./types";

/**
 * Per-product constraint check used only when a run row has no `constraints` field.
 * It is a light mirror of intent/normalize.py::satisfies over the fields the UI has
 * (title, price_cad). The pipeline's own check is preferred whenever present.
 */
const LIGHT = ["light", "pastel", "white", "off-white", "ivory", "cream", "beige", "nude", "blush", "pale", "champagne"];
const DARK = ["dark", "black", "navy", "charcoal", "burgundy", "maroon"];
const NEG = /(faux|vegan|synthetic|imitation|fake|man-made|non-?|no|without|free of|plant-based|pu)[\s-]*$/;

function mentions(text: string, term: string, ignoreNegated = false): boolean {
  const t = term.toLowerCase();
  let idx = text.indexOf(t);
  while (idx !== -1) {
    const before = text.slice(Math.max(0, idx - 20), idx);
    const after = text.slice(idx + t.length, idx + t.length + 6);
    const negated = ignoreNegated && (NEG.test(before) || /^[\s-]*free/.test(after));
    if (!negated) return true;
    idx = text.indexOf(t, idx + t.length);
  }
  return false;
}

export function checkConstraints(item: RankedItem, intent: Intent | null | undefined): ConstraintResult {
  if (item.constraints) return item.constraints;
  if (!intent) return { ok: true, reasons: [] };
  const reasons: string[] = [];
  let failed = false;
  const text = `${item.title ?? ""}`.toLowerCase();
  const price = item.price_cad ?? (item.currency === (intent.currency ?? "CAD") ? item.price : null);
  if (intent.price_max != null || intent.price_min != null) {
    if (price == null) reasons.push("unverified: no CAD price");
    else {
      if (intent.price_max != null && price > intent.price_max) {
        reasons.push(`price ${price} > max ${intent.price_max}`);
        failed = true;
      }
      if (intent.price_min != null && price < intent.price_min) {
        reasons.push(`price ${price} < min ${intent.price_min}`);
        failed = true;
      }
    }
  }
  const color = intent.attributes?.color;
  if (color) {
    const words = color === "light" ? LIGHT : color === "dark" ? DARK : [color];
    if (!words.some((w) => mentions(text, w))) {
      reasons.push(`colour '${color}' not found`);
      failed = true;
    }
  }
  for (const ex of intent.exclude ?? []) {
    if (mentions(text, ex, true)) {
      reasons.push(`contains excluded '${ex}'`);
      failed = true;
    }
  }
  return { ok: !failed, reasons };
}

/** Short human labels for the constraints an intent imposes. */
export function constraintChips(intent: Intent | null | undefined): string[] {
  if (!intent) return [];
  const chips: string[] = [];
  const cur = intent.currency ?? "CAD";
  if (intent.price_max != null) chips.push(`≤ ${intent.price_max} ${cur}`);
  if (intent.price_min != null) chips.push(`≥ ${intent.price_min} ${cur}`);
  const a = intent.attributes ?? {};
  if (a.color) chips.push(`colour: ${a.color}`);
  if (a.size) chips.push(`size: ${a.size}`);
  if (a.material) chips.push(`material: ${a.material}`);
  for (const ex of intent.exclude ?? []) chips.push(`no ${ex}`);
  return chips;
}
