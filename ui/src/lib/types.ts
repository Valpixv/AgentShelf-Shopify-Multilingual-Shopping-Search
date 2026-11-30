export type Language = "en" | "zh" | "yue" | "mixed";
export type SystemId = "A" | "B" | "C";
export const SYSTEMS: SystemId[] = ["A", "B", "C"];
export const LANGUAGES: Language[] = ["en", "zh", "yue", "mixed"];

export const SYSTEM_LABEL: Record<SystemId, string> = {
  A: "Keyword baseline",
  B: "Shop Catalog (raw query)",
  C: "AgentShelf",
};

export const SYSTEM_BLURB: Record<SystemId, string> = {
  A: "BM25-style keyword match on the raw text",
  B: "search_catalog with the shopper's words as-is",
  C: "Shopify Catalog (3 searches: raw, intent, English rewrite) → fused with keyword + multilingual-embedding signals → constraint check",
};

export const LANGUAGE_LABEL: Record<string, string> = {
  all: "All",
  en: "English",
  zh: "Mandarin 普通话",
  yue: "Cantonese 粵語",
  mixed: "Code-mixed",
};

export interface Intent {
  category: string | null;
  attributes: {
    color?: string | null;
    size?: string | null;
    material?: string | null;
    style?: string | null;
  };
  price_min: number | null;
  price_max: number | null;
  currency: string | null;
  audience: string | null;
  occasion: string | null;
  must_have: string[];
  exclude: string[];
  language: Language;
  [k: string]: unknown;
}

export interface Query {
  id: string;
  text: string;
  language: Language;
  tags: Record<string, boolean> | string[];
  gold_intent?: Intent | null;
  source?: string;
  [k: string]: unknown;
}

export type CheckStatus = "pass" | "fail" | "unknown";
export interface ConstraintCheck {
  constraint: string;
  status: CheckStatus;
  detail: string;
}

export interface ConstraintResult {
  ok: boolean;
  reasons: string[];
  /** From eval/grader.py: overall verdict and one verdict per constraint (unknown is never a pass). */
  status?: CheckStatus | "n/a";
  checks?: ConstraintCheck[];
}

export interface RankedItem {
  product_id: string;
  title: string;
  price: number | null;
  currency: string | null;
  price_cad: number | null;
  url: string | null;
  image_url: string | null;
  shop: string | null;
  score: number | null;
  shop_domain?: string | null;
  variant_id?: string | null;
  constraints?: ConstraintResult;
  relevance?: number | null;
  [k: string]: unknown;
}

export interface RunRow {
  id: string;
  system: SystemId;
  ranked: RankedItem[];
  latency_ms?: Record<string, number>;
  intent?: Intent;
  catalog_query?: unknown;
  [k: string]: unknown;
}

export type DataSource = "real" | "fixture" | "live" | "missing";

export interface ResultsPayload {
  query: Query | null;
  intent: Intent | null;
  intentSource: string;
  systems: Partial<Record<SystemId, RunRow>>;
  sources: Partial<Record<SystemId, DataSource>>;
  mode: "precomputed" | "live" | "nearest" | "none";
  note?: string;
}

/** Flat benchmark row: system × language (+ any metric keys). */
export interface BenchmarkRow {
  system: string;
  language: string;
  [metric: string]: string | number | null | undefined;
}

export interface BenchmarkPayload {
  rows: BenchmarkRow[];
  metrics: string[];
  systems: Record<string, string>;
  notes?: string;
  source: DataSource;
  constraintSource: DataSource;
  generatedAt?: string;
}
