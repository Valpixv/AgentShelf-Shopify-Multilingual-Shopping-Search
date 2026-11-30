import { promises as fs } from "node:fs";
import path from "node:path";

import type { Metadata } from "next";
import { Suspense } from "react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { rootDir } from "@/lib/data";

import { BenchmarkClient } from "./benchmark-client";

export const metadata: Metadata = { title: "Benchmark" };

type Row = { strict: number | null; lenient: number | null; unknown: number | null; success: number | null; success_rel: number | null; top1_violation: number | null; n_queries: number };
type Diff = { mean_pp: number | null; ci95_pp: number[] | null; n: number };
type V2 = {
  systems: Record<string, Record<string, Row>>;
  paired_differences: Record<string, Record<string, Diff>>;
  definitions: Record<string, string>;
};

const SYS = { A: "Keyword baseline", B: "Shop Catalog (raw query)", C: "AgentShelf" } as const;
const COLS: { key: keyof Row; label: string; lowerIsBetter?: boolean }[] = [
  { key: "strict", label: "Strict sat. @5" },
  { key: "lenient", label: "Lenient sat. @5" },
  { key: "unknown", label: "Unknown @5", lowerIsBetter: true },
  { key: "success", label: "Success @5" },
  { key: "success_rel", label: "Success + relevant @5" },
  { key: "top1_violation", label: "Top-1 violation", lowerIsBetter: true },
];

async function loadV2(): Promise<V2 | null> {
  try {
    return JSON.parse(await fs.readFile(path.join(rootDir(), "eval", "results", "constraints_v2.json"), "utf8")) as V2;
  } catch {
    return null;
  }
}

function pct(v: number | null | undefined) {
  return v == null ? "—" : `${v.toFixed(1)}%`;
}

function diff(d: Diff | undefined) {
  if (!d || d.mean_pp == null) return "—";
  const ci = d.ci95_pp ? ` [${d.ci95_pp[0]}, ${d.ci95_pp[1]}]` : "";
  return `${d.mean_pp > 0 ? "+" : ""}${d.mean_pp} pp${ci}`;
}

async function ConstraintsV2() {
  const v2 = await loadV2();
  if (!v2) return null;
  const sys = Object.keys(SYS) as (keyof typeof SYS)[];
  return (
    <div className="mx-auto max-w-7xl px-4 pt-8 sm:px-6">
      <Card>
        <CardHeader>
          <CardTitle>Did the results match what the shopper asked for? (independent grader, all 300 queries)</CardTitle>
          <CardDescription>
            Every top-5 result is checked against the hand-written intent: category, audience, price in CAD, colour, size, material,
            must-haves and exclusions. Each check is pass, fail or <span className="text-amber-200">unknown</span> (the listing
            doesn&apos;t say). Strict counts unknown as not met; lenient counts it as met. The grader is separate from AgentShelf&apos;s
            own filter, so C is not graded by its own code.
          </CardDescription>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b text-left text-xs text-muted-foreground">
                <th className="py-2 pr-3 font-medium">System</th>
                {COLS.map((c) => (
                  <th key={c.key} className="py-2 pr-3 text-right font-medium" title={v2.definitions[c.key]}>
                    {c.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {sys.map((s) => {
                const r = v2.systems[s]?.all;
                return (
                  <tr key={s} className="border-b last:border-0">
                    <td className="py-2 pr-3 font-medium">
                      {s} · {SYS[s]}
                    </td>
                    {COLS.map((c) => (
                      <td key={c.key} className="py-2 pr-3 text-right tabular-nums">
                        {pct(r?.[c.key] as number | null)}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="mt-3 text-xs text-muted-foreground">
            C − B (paired, 95% bootstrap CI): strict {diff(v2.paired_differences["C-B"]?.strict)} · success{" "}
            {diff(v2.paired_differences["C-B"]?.success)} · top-1 violation {diff(v2.paired_differences["C-B"]?.top1_violation)}.{" "}
            C − A: strict {diff(v2.paired_differences["C-A"]?.strict)} · success {diff(v2.paired_differences["C-A"]?.success)}.
            Success + relevant uses the starter-60 relevance labels (AI-judged; human audit pending).
          </p>
        </CardContent>
      </Card>
    </div>
  );
}

export default function BenchmarkPage() {
  return (
    <>
      <Suspense fallback={null}>
        <ConstraintsV2 />
      </Suspense>
      <BenchmarkClient />
    </>
  );
}
