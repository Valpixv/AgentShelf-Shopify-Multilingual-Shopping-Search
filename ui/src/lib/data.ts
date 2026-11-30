import "server-only";

import { promises as fs } from "node:fs";
import path from "node:path";

import type {
  BenchmarkPayload,
  ConstraintCheck,
  ConstraintResult,
  BenchmarkRow,
  DataSource,
  Query,
  RunRow,
  SystemId,
} from "./types";
import { SYSTEMS } from "./types";

/**
 * Where data lives.
 *   DATA_DIR        defaults to ../data (relative to ui/), i.e. agentshelf/data
 *   AGENTSHELF_ROOT defaults to the parent of DATA_DIR (used for eval/results and python -m ...)
 *   fixtures        ui/fixtures, used for anything the pipeline has not produced yet
 */
export function dataDir(): string {
  return path.resolve(/*turbopackIgnore: true*/ process.env.DATA_DIR || path.join(process.cwd(), "..", "data"));
}

export function rootDir(): string {
  return path.resolve(/*turbopackIgnore: true*/ process.env.AGENTSHELF_ROOT || path.join(dataDir(), ".."));
}

export function fixturesDir(): string {
  return path.join(process.cwd(), "fixtures");
}

async function readText(file: string): Promise<string | null> {
  try {
    // data files live outside ui/ and change at runtime: read them, don't trace them into the bundle
    return await fs.readFile(/*turbopackIgnore: true*/ file, "utf8");
  } catch {
    return null;
  }
}

function parseJsonl<T>(text: string): T[] {
  const out: T[] = [];
  for (const line of text.split(/\r?\n/)) {
    const t = line.trim();
    if (!t) continue;
    try {
      out.push(JSON.parse(t) as T);
    } catch {
      // skip malformed lines (a run may still be writing)
    }
  }
  return out;
}

/** Try the real file first, then the fixture. */
async function readWithFallback(
  realPath: string,
  fixturePath: string,
): Promise<{ text: string; source: DataSource } | null> {
  const real = await readText(realPath);
  if (real && real.trim()) return { text: real, source: "real" };
  const fx = await readText(fixturePath);
  if (fx && fx.trim()) return { text: fx, source: "fixture" };
  return null;
}

export async function loadQueries(): Promise<{ queries: Query[]; source: DataSource }> {
  const r = await readWithFallback(
    path.join(dataDir(), "queries.jsonl"),
    path.join(fixturesDir(), "queries.jsonl"),
  );
  if (!r) return { queries: [], source: "missing" };
  const queries = parseJsonl<Query>(r.text);
  // the scripted agent demo query only exists in fixtures; keep it available
  if (r.source === "real") {
    const fx = await readText(path.join(fixturesDir(), "queries.jsonl"));
    if (fx) {
      const ids = new Set(queries.map((q) => q.id));
      for (const q of parseJsonl<Query>(fx)) if (!ids.has(q.id) && q.source === "demo") queries.push(q);
    }
  }
  return { queries, source: r.source };
}

export interface RunsBundle {
  bySystem: Record<SystemId, Map<string, RunRow>>;
  sources: Record<SystemId, DataSource>;
}

/** Per-system: real data/runs/{A,B,C}.jsonl if present, else fixture. Fixture rows fill ids missing from real runs. */
export async function loadRuns(): Promise<RunsBundle> {
  const bySystem = {} as Record<SystemId, Map<string, RunRow>>;
  const sources = {} as Record<SystemId, DataSource>;
  await Promise.all(
    SYSTEMS.map(async (s) => {
      const m = new Map<string, RunRow>();
      const real = await readText(path.join(dataDir(), "runs", `${s}.jsonl`));
      const fx = await readText(path.join(fixturesDir(), "runs", `${s}.jsonl`));
      let source: DataSource = "missing";
      if (fx) {
        for (const r of parseJsonl<RunRow>(fx)) m.set(r.id, { ...r, _source: "fixture" });
        source = "fixture";
      }
      if (real && real.trim()) {
        for (const r of parseJsonl<RunRow>(real)) m.set(r.id, { ...r, _source: "real" });
        source = "real";
      }
      bySystem[s] = m;
      sources[s] = source;
    }),
  );
  await attachGrades(bySystem);
  return { bySystem, sources };
}

// ---------------------------------------------------------------------------
// Benchmark: accept several plausible shapes and flatten to rows (system × language).
// ---------------------------------------------------------------------------
type Json = unknown;
const isObj = (v: Json): v is Record<string, Json> => !!v && typeof v === "object" && !Array.isArray(v);
const LANG_KEYS = new Set(["all", "overall", "en", "zh", "yue", "mixed"]);
const normLang = (k: string) => (k === "overall" ? "all" : k);

function flattenSystem(system: string, v: Json, rows: BenchmarkRow[]) {
  if (!isObj(v)) return;
  const keys = Object.keys(v);
  const langKeys = keys.filter((k) => LANG_KEYS.has(k) && isObj(v[k]));
  if (langKeys.length) {
    // system -> language -> metrics
    for (const lk of langKeys) {
      const metrics = v[lk] as Record<string, Json>;
      const row: BenchmarkRow = { system, language: normLang(lk) };
      for (const [mk, mv] of Object.entries(metrics)) if (typeof mv === "number" || mv === null) row[mk] = mv;
      rows.push(row);
    }
    // numeric top-level metrics apply to "all"
    const top = keys.filter((k) => typeof v[k] === "number");
    if (top.length) {
      let all = rows.find((r) => r.system === system && r.language === "all");
      if (!all) rows.push((all = { system, language: "all" }));
      for (const k of top) if (all[k] === undefined) all[k] = v[k] as number;
    }
    return;
  }
  // system -> metric -> (number | language -> number)
  const byLang: Record<string, BenchmarkRow> = {};
  const get = (lang: string) => (byLang[lang] ??= { system, language: lang });
  for (const [mk, mv] of Object.entries(v)) {
    if (typeof mv === "number") get("all")[mk] = mv;
    else if (isObj(mv)) {
      for (const [lk, x] of Object.entries(mv)) if (LANG_KEYS.has(lk) && typeof x === "number") get(normLang(lk))[mk] = x;
    }
  }
  rows.push(...Object.values(byLang));
}

export function normalizeBenchmark(doc: Json): { rows: BenchmarkRow[]; systems: Record<string, string>; notes?: string; generatedAt?: string } {
  const rows: BenchmarkRow[] = [];
  let systems: Record<string, string> = {};
  let notes: string | undefined;
  let generatedAt: string | undefined;
  const pushRow = (r: Json) => {
    if (isObj(r) && typeof r.system === "string") {
      const row: BenchmarkRow = { system: r.system, language: normLang(String(r.language ?? r.lang ?? "all")) };
      for (const [k, x] of Object.entries(r)) if (k !== "system" && k !== "language" && k !== "lang" && (typeof x === "number" || x === null)) row[k] = x;
      rows.push(row);
    }
  };
  if (Array.isArray(doc)) doc.forEach(pushRow);
  else if (isObj(doc)) {
    if (typeof doc.notes === "string") notes = doc.notes;
    if (typeof doc.generated_at === "string") generatedAt = doc.generated_at;
    if (Array.isArray(doc.rows)) doc.rows.forEach(pushRow);
    else {
      const container = [doc.results, doc.metrics, doc.by_system, doc.systems, doc].find(
        (c) => isObj(c) && Object.keys(c).some((k) => /^[A-C]$/.test(k) && isObj(c[k])),
      ) as Record<string, Json> | undefined;
      if (container) for (const [s, v] of Object.entries(container)) if (/^[A-C]$/.test(s)) flattenSystem(s, v, rows);
    }
    // system labels: {A: "Keyword"} style
    if (isObj(doc.systems) && Object.values(doc.systems).every((x) => typeof x === "string")) {
      systems = doc.systems as Record<string, string>;
    }
  }
  return { rows, systems, notes, generatedAt };
}

function mergeConstraintReport(rows: BenchmarkRow[], doc: Json) {
  if (!isObj(doc)) return;
  const metric = typeof doc.metric === "string" ? doc.metric : "constraint_sat@5";
  const container = [doc.systems, doc.results, doc].find(
    (c) => isObj(c) && Object.keys(c).some((k) => /^[A-C]$/.test(k)),
  ) as Record<string, Json> | undefined;
  if (!container) return;
  for (const [s, v] of Object.entries(container)) {
    if (!/^[A-C]$/.test(s) || !isObj(v)) continue;
    for (const [lk, x] of Object.entries(v)) {
      if (!LANG_KEYS.has(lk)) continue;
      const val = typeof x === "number" ? x : isObj(x) && typeof x[metric] === "number" ? (x[metric] as number) : null;
      if (val === null) continue;
      const lang = normLang(lk);
      let row = rows.find((r) => r.system === s && r.language === lang);
      if (!row) rows.push((row = { system: s, language: lang }));
      if (row[metric] === undefined || row[metric] === null) row[metric] = val;
    }
  }
}

export async function loadBenchmark(): Promise<BenchmarkPayload> {
  const bench = await readWithFallback(
    path.join(rootDir(), "eval", "results", "benchmark.json"),
    path.join(fixturesDir(), "benchmark.json"),
  );
  const cons = await readWithFallback(
    path.join(dataDir(), "runs", "constraint_report.json"),
    path.join(fixturesDir(), "constraint_report.json"),
  );
  let rows: BenchmarkRow[] = [];
  let systems: Record<string, string> = {};
  let notes: string | undefined;
  let generatedAt: string | undefined;
  if (bench) {
    try {
      ({ rows, systems, notes, generatedAt } = normalizeBenchmark(JSON.parse(bench.text)));
    } catch {
      rows = [];
    }
  }
  if (cons) {
    try {
      mergeConstraintReport(rows, JSON.parse(cons.text));
    } catch {
      // ignore malformed report
    }
  }
  const metricSet = new Set<string>();
  for (const r of rows) for (const k of Object.keys(r)) if (k !== "system" && k !== "language") metricSet.add(k);
  return {
    rows,
    metrics: orderMetrics([...metricSet]),
    systems,
    notes,
    generatedAt,
    source: bench?.source ?? "missing",
    constraintSource: cons?.source ?? "missing",
  };
}

const METRIC_ORDER = [
  "ndcg@10", "recall@10", "mrr", "mrr@10", "constraint_sat@5", "intent_f1",
  "latency_p50_ms", "latency_p95_ms", "p50_ms", "p95_ms", "cost_per_1k_usd", "n_queries",
];

function orderMetrics(ms: string[]): string[] {
  const rank = (m: string) => {
    const i = METRIC_ORDER.indexOf(m.toLowerCase());
    return i === -1 ? METRIC_ORDER.length : i;
  };
  return ms.sort((a, b) => rank(a) - rank(b) || a.localeCompare(b));
}

/** Per-product verdicts from `python -m eval.constraint_eval` (data/runs/grades.jsonl), keyed by query/system/rank. */
async function attachGrades(bySystem: Record<SystemId, Map<string, RunRow>>): Promise<void> {
  const txt = await readText(path.join(dataDir(), "runs", "grades.jsonl"));
  if (!txt) return;
  type G = { qid: string; system: SystemId; rank: number; product_id: string; status: ConstraintResult["status"]; checks: ConstraintCheck[] };
  for (const g of parseJsonl<G>(txt)) {
    const item = bySystem[g.system]?.get(g.qid)?.ranked?.[g.rank - 1];
    if (!item || item.product_id !== g.product_id) continue;
    item.constraints = {
      ok: g.status === "pass",
      status: g.status,
      checks: g.checks,
      reasons: g.checks.filter((c) => c.status !== "pass").map((c) => `${c.status}: ${c.detail}`),
    };
  }
}

/** Locked test set (eval/results/test_locked.json): per-query scores for B and the current C ("C3", Catalog+ v3). */
export type LockedTest = { n: number; B: { ndcg: number; p5: number; succ: number }; C: { ndcg: number; p5: number; succ: number } };

export async function loadLockedTest(): Promise<LockedTest | null> {
  try {
    const raw = JSON.parse(await fs.readFile(path.join(rootDir(), "eval", "results", "test_locked.json"), "utf8")) as Record<
      string,
      Record<string, { ndcg: number; p5: number; succ: number }>
    >;
    const mean = (sys: string) => {
      const rows = Object.values(raw[sys] ?? {});
      const avg = (k: "ndcg" | "p5" | "succ") => rows.reduce((s, r) => s + r[k], 0) / rows.length;
      return rows.length ? { n: rows.length, m: { ndcg: avg("ndcg"), p5: avg("p5"), succ: avg("succ") } } : null;
    };
    const b = mean("B");
    const c = mean("C3");
    if (!b || !c) return null;
    return { n: c.n, B: b.m, C: c.m };
  } catch {
    return null;
  }
}
