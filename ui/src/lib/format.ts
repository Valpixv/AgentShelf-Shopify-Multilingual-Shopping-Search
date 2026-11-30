export function formatMoney(amount: number | null | undefined, currency: string | null | undefined): string {
  if (amount == null || Number.isNaN(amount)) return "—";
  const cur = (currency || "").toUpperCase();
  try {
    return new Intl.NumberFormat("en-CA", {
      style: "currency",
      currency: cur || "CAD",
      currencyDisplay: "code",
      maximumFractionDigits: amount >= 1000 ? 0 : 2,
    })
      .format(amount)
      .replace(/ /g, " ");
  } catch {
    return `${amount.toFixed(2)} ${cur}`;
  }
}

/** Format a metric value: ratios (0..1) as %, ms as ms, costs as $. */
export function formatMetric(metric: string, v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return "—";
  const m = metric.toLowerCase();
  if (m.includes("ms") || m.includes("latency")) return `${Math.round(v).toLocaleString()} ms`;
  if (m.includes("cost") || m.includes("usd") || m.includes("$")) return `$${v.toFixed(v < 1 ? 3 : 2)}`;
  if (m.startsWith("n_") || m === "n" || m.includes("count")) return v.toLocaleString();
  // the pipeline stores ratios (0..1) for some metrics and percents (0..100) for constraint sat
  if (m.includes("sat") || m.includes("rate") || m.includes("pct") || m.includes("%"))
    return `${(v > 1 ? v : v * 100).toFixed(1)}%`;
  return v.toFixed(3);
}

export const METRIC_LABEL: Record<string, string> = {
  "ndcg@10": "NDCG@10",
  "recall@10": "Recall@10",
  mrr: "MRR",
  "mrr@10": "MRR@10",
  "constraint_sat@5": "Constraint sat. @5",
  intent_f1: "Intent F1",
  latency_p50_ms: "p50 latency",
  latency_p95_ms: "p95 latency",
  p50_ms: "p50 latency",
  p95_ms: "p95 latency",
  cost_per_1k_usd: "$ / 1k queries",
  n_queries: "Queries",
};

/** Lower is better for these metrics (used for "best" highlighting). */
export function lowerIsBetter(metric: string): boolean {
  const m = metric.toLowerCase();
  return m.includes("latency") || m.includes("ms") || m.includes("cost");
}

export function metricLabel(m: string): string {
  return METRIC_LABEL[m] ?? m.replace(/_/g, " ");
}
