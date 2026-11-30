import { connection } from "next/server";

import { loadQueries, loadRuns } from "@/lib/data";
import { SYSTEMS } from "@/lib/types";

export async function GET() {
  await connection();
  const [{ queries, source }, runs] = await Promise.all([loadQueries(), loadRuns()]);
  const light = queries.map((q) => ({
    id: q.id,
    text: q.text,
    language: q.language,
    tags: q.tags,
    source: q.source,
    has_results: SYSTEMS.some((s) => runs.bySystem[s].has(q.id)),
  }));
  return Response.json({ queries: light, source, runSources: runs.sources });
}
