import "server-only";

import { loadQueries, loadRuns } from "./data";
import { moduleExists, parseJsonOutput, runPythonModule, type PyResult } from "./python";
import type { DataSource, Intent, Query, RankedItem, ResultsPayload, RunRow, SystemId } from "./types";
import { SYSTEMS } from "./types";

const norm = (s: string) => s.normalize("NFKC").replace(/\s+/g, " ").trim().toLowerCase();

export async function getPrecomputed(id: string): Promise<ResultsPayload | null> {
  const [{ queries }, runs] = await Promise.all([loadQueries(), loadRuns()]);
  const query = queries.find((q) => q.id === id) ?? null;
  return buildPayload(query, id, runs);
}

function buildPayload(
  query: Query | null,
  id: string,
  runs: Awaited<ReturnType<typeof loadRuns>>,
): ResultsPayload | null {
  const systems: Partial<Record<SystemId, RunRow>> = {};
  const sources: Partial<Record<SystemId, DataSource>> = {};
  for (const s of SYSTEMS) {
    const row = runs.bySystem[s].get(id);
    if (row) {
      systems[s] = row;
      sources[s] = (row._source as DataSource) ?? runs.sources[s];
    } else sources[s] = "missing";
  }
  if (!query && !Object.keys(systems).length) return null;
  const cIntent = systems.C?.intent ?? null;
  const intent = cIntent ?? query?.gold_intent ?? null;
  return {
    query,
    intent,
    intentSource: cIntent ? "pipeline (system C)" : query?.gold_intent ? "gold label" : "none",
    systems,
    sources,
    mode: Object.keys(systems).length ? "precomputed" : "none",
  };
}

/** Accept a few plausible output shapes from `python -m pipeline.query`. */
function normalizePipelineOutput(out: unknown, stdout: string): { intent: Intent | null; systems: Partial<Record<SystemId, RunRow>> } | null {
  const systems: Partial<Record<SystemId, RunRow>> = {};
  let intent: Intent | null = null;
  const asRow = (s: SystemId, v: unknown): RunRow | null => {
    if (Array.isArray(v)) return { id: "live", system: s, ranked: v as RankedItem[] };
    if (v && typeof v === "object" && Array.isArray((v as RunRow).ranked)) return { ...(v as RunRow), system: s };
    return null;
  };
  const take = (obj: Record<string, unknown>) => {
    for (const s of SYSTEMS) {
      const r = asRow(s, obj[s]);
      if (r) systems[s] = r;
    }
  };
  if (Array.isArray(out)) {
    for (const r of out) if (r && typeof r === "object" && SYSTEMS.includes((r as RunRow).system)) systems[(r as RunRow).system] = r as RunRow;
  } else if (out && typeof out === "object") {
    const o = out as Record<string, unknown>;
    intent = (o.intent as Intent) ?? null;
    for (const key of ["results", "systems", "runs"]) if (o[key] && typeof o[key] === "object") take(o[key] as Record<string, unknown>);
    take(o);
    if (SYSTEMS.includes(o.system as SystemId) && Array.isArray(o.ranked)) systems[o.system as SystemId] = o as unknown as RunRow;
  }
  if (!Object.keys(systems).length) {
    // JSONL: one row per line
    for (const line of stdout.split(/\r?\n/)) {
      try {
        const r = JSON.parse(line) as RunRow & { intent?: Intent };
        if (SYSTEMS.includes(r.system)) systems[r.system] = r;
        if (!intent && r.intent) intent = r.intent;
      } catch {
        // not JSON
      }
    }
  }
  if (!intent) intent = systems.C?.intent ?? null;
  return Object.keys(systems).length ? { intent, systems } : null;
}

export async function parseIntentLive(text: string): Promise<{ intent: Intent | null; ms: number; error?: string }> {
  if (!moduleExists("intent.parse")) return { intent: null, ms: 0, error: "intent.parse not found" };
  const r = await runPythonModule("intent.parse", [text], 20_000);
  const parsed = r.ok ? (parseJsonOutput(r.stdout) as Intent | null) : null;
  return { intent: parsed, ms: r.ms, error: r.ok ? undefined : (r.stderr || r.error || "").slice(-400) };
}

/** Free-text search: exact saved match or live results for the submitted request. */
export async function searchText(text: string): Promise<ResultsPayload & { trace: string[] }> {
  const trace: string[] = [];
  const [{ queries }, runs] = await Promise.all([loadQueries(), loadRuns()]);
  const hasRuns = (id: string) => SYSTEMS.some((s) => runs.bySystem[s].has(id));

  const exact = queries.find((q) => norm(q.text) === norm(text) && hasRuns(q.id));
  if (exact) {
    trace.push(`exact match with precomputed query ${exact.id}`);
    return { ...(buildPayload(exact, exact.id, runs) as ResultsPayload), trace };
  }

  if (moduleExists("pipeline.query")) {
    // Reuse the loaded model without starting a Python interpreter for every search.
    let r: PyResult;
    const started = Date.now();
    try {
      const response = await fetch("http://127.0.0.1:8770/", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ text }),
        signal: AbortSignal.timeout(60_000),
        cache: "no-store",
      });
      const stdout = await response.text();
      r = { ok: response.ok, stdout, stderr: "", ms: Date.now() - started };
      trace.push("used warm ranking service");
    } catch (error) {
      const cause = (error as { cause?: { code?: string } }).cause;
      if (cause?.code === "ECONNREFUSED") {
        r = await runPythonModule("pipeline.query", ["--", text], Number(process.env.PIPELINE_TIMEOUT_MS || 60_000));
      } else {
        // A busy or timed-out service must not receive the same expensive job twice.
        r = { ok: false, stdout: "", stderr: "Ranking service did not finish within the search deadline.", ms: Date.now() - started };
      }
    }
    trace.push(`python -m pipeline.query → ${r.ok ? "ok" : "failed"} in ${r.ms} ms`);
    if (r.ok) {
      const res = normalizePipelineOutput(parseJsonOutput(r.stdout), r.stdout);
      if (res) {
        const sources: Partial<Record<SystemId, DataSource>> = {};
        for (const s of SYSTEMS) sources[s] = res.systems[s] ? "live" : "missing";
        return {
          query: { id: "live", text, language: res.intent?.language ?? "en", tags: {} },
          intent: res.intent,
          intentSource: "pipeline (live)",
          systems: res.systems,
          sources,
          mode: "live",
          trace,
        };
      }
      trace.push("pipeline output not recognised");
    } else {
      trace.push((r.stderr || r.error || "").split(/\r?\n/).filter(Boolean).slice(-2).join(" | "));
    }
  } else {
    trace.push("pipeline.query not available");
  }

  const live = await parseIntentLive(text);
  trace.push(live.intent ? `python -m intent.parse → ok in ${live.ms} ms` : `intent.parse unavailable (${live.error ?? "unknown"})`);

  return {
    query: { id: "live", text, language: live.intent?.language ?? "en", tags: {} },
    intent: live.intent,
    intentSource: live.intent ? "intent.parse (live)" : "none",
    systems: {},
    sources: {},
    mode: "none",
    note: "Live search could not complete. Please try again. You can also select a saved benchmark query from the sidebar.",
    trace,
  };
}
