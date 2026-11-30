import { connection } from "next/server";

import { checkConstraints } from "@/lib/constraints";
import { loadBenchmark, loadQueries, loadRuns } from "@/lib/data";
import { SYSTEMS, type SystemId } from "@/lib/types";

/** Aggregate metrics + a per-query summary (constraint sat@5 and latency per system) for drill-down. */
export async function GET() {
  await connection();
  const [bench, { queries }, runs] = await Promise.all([loadBenchmark(), loadQueries(), loadRuns()]);
  const perQuery = [];
  for (const q of queries) {
    const systems: Partial<Record<SystemId, { sat5: number | null; latency: number | null; n: number }>> = {};
    let any = false;
    const intent = runs.bySystem.C.get(q.id)?.intent ?? q.gold_intent ?? null;
    for (const s of SYSTEMS) {
      const row = runs.bySystem[s].get(q.id);
      if (!row) continue;
      any = true;
      const top = row.ranked.slice(0, 5);
      const ok = top.filter((it) => checkConstraints(it, intent).ok).length;
      systems[s] = {
        sat5: top.length ? ok / top.length : null,
        latency: row.latency_ms?.total ?? null,
        n: row.ranked.length,
      };
    }
    if (any) perQuery.push({ id: q.id, text: q.text, language: q.language, systems });
  }
  return Response.json({ ...bench, perQuery, runSources: runs.sources });
}
