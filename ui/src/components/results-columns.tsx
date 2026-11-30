"use client";

import { ProductCard } from "@/components/product-card";
import { SourceBadge } from "@/components/source-badge";
import { checkConstraints } from "@/lib/constraints";
import type { DataSource, Intent, RunRow, SystemId } from "@/lib/types";
import { SYSTEM_BLURB, SYSTEM_LABEL, SYSTEMS } from "@/lib/types";
import { cn } from "@/lib/utils";

export function ResultsColumns({
  systems,
  sources,
  intent,
  limit = 10,
  compact = true,
}: {
  systems: Partial<Record<SystemId, RunRow>>;
  sources?: Partial<Record<SystemId, DataSource>>;
  intent: Intent | null;
  limit?: number;
  compact?: boolean;
}) {
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      {SYSTEMS.map((s) => {
        const row = systems[s];
        const items = (row?.ranked ?? []).slice(0, limit);
        const checks = items.map((it) => checkConstraints(it, intent));
        const top5 = checks.slice(0, 5);
        const st = top5.map((c) => c.status ?? (c.ok ? "pass" : "fail"));
        const checkable = st.some((x) => x !== "n/a");
        // strict: unknown counts as not met (eval/grader.py); n/a when nothing in the request is checkable
        const sat = top5.length && checkable ? st.filter((x) => x === "pass").length / top5.length : null;
        const unknown = st.filter((x) => x === "unknown").length;
        const lat = row?.latency_ms?.total;
        return (
          <section
            key={s}
            className={cn("flex min-w-0 flex-col rounded-xl border bg-muted/20", s === "C" && "border-brand/40 bg-brand/[0.03]")}
          >
            <header className="space-y-1 border-b p-3">
              <div className="flex items-center gap-2">
                <span
                  className={cn(
                    "grid size-6 place-items-center rounded-md text-xs font-bold",
                    s === "C" ? "bg-brand text-brand-foreground" : "bg-foreground/10",
                  )}
                >
                  {s}
                </span>
                <h3 className="text-sm font-semibold">{SYSTEM_LABEL[s]}</h3>
                {sources && <SourceBadge source={sources[s]} className="ml-auto" />}
              </div>
              <p className="text-xs text-muted-foreground">{SYSTEM_BLURB[s]}</p>
              <div className="flex gap-4 pt-1 text-xs">
                <span>
                  <span className="text-muted-foreground" title="Share of the top 5 that pass every checkable constraint. Unknown (the listing doesn't say) counts as not met.">Strict constraint sat. @5 </span>
                  <span
                    className={cn(
                      "font-semibold tabular-nums",
                      sat === null ? "" : sat >= 0.8 ? "text-pass" : sat < 0.5 ? "text-fail" : "",
                    )}
                  >
                    {sat === null ? (top5.length ? "n/a" : "—") : `${Math.round(sat * 100)}%`}
                  </span>
                  {unknown > 0 && <span className="text-amber-200"> · {unknown} unknown</span>}
                </span>
                {lat !== undefined && (
                  <span>
                    <span className="text-muted-foreground">latency </span>
                    <span className="font-semibold tabular-nums">{Math.round(lat).toLocaleString()} ms</span>
                  </span>
                )}
              </div>
            </header>
            <div className="flex flex-col gap-2 p-2">
              {items.length === 0 && (
                <p className="p-4 text-center text-sm text-muted-foreground">No results for this system.</p>
              )}
              {items.map((it, i) => (
                <ProductCard key={`${it.product_id}-${i}`} item={it} rank={i + 1} constraints={checks[i]} compact={compact} />
              ))}
            </div>
          </section>
        );
      })}
    </div>
  );
}
