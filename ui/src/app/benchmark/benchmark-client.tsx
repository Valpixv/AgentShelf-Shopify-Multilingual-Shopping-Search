"use client";

import { ArrowDownIcon, ArrowUpIcon, ChevronsUpDownIcon, XIcon } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { IntentView } from "@/components/intent-view";
import { ResultsColumns } from "@/components/results-columns";
import { SourceBadge } from "@/components/source-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { getJson } from "@/lib/client";
import { formatMetric, lowerIsBetter, metricLabel } from "@/lib/format";
import type { BenchmarkPayload, BenchmarkRow, DataSource, ResultsPayload, SystemId } from "@/lib/types";
import { LANGUAGE_LABEL, SYSTEM_LABEL, SYSTEMS } from "@/lib/types";
import { cn } from "@/lib/utils";

interface PerQuery {
  id: string;
  text: string;
  language: string;
  systems: Partial<Record<SystemId, { sat5: number | null; latency: number | null; n: number }>>;
}
type BenchResponse = BenchmarkPayload & { perQuery: PerQuery[]; runSources: Record<SystemId, DataSource> };

const LANG_ORDER = ["all", "en", "zh", "yue", "mixed"];
type SortDir = "asc" | "desc";

function SortHead({
  label,
  active,
  dir,
  onClick,
  className,
}: {
  label: React.ReactNode;
  active: boolean;
  dir: SortDir;
  onClick: () => void;
  className?: string;
}) {
  return (
    <TableHead className={className}>
      <button onClick={onClick} className="inline-flex items-center gap-1 hover:text-foreground">
        {label}
        {active ? (
          dir === "asc" ? <ArrowUpIcon className="size-3" /> : <ArrowDownIcon className="size-3" />
        ) : (
          <ChevronsUpDownIcon className="size-3 opacity-40" />
        )}
      </button>
    </TableHead>
  );
}

function satClass(v: number | null | undefined) {
  if (v == null) return "text-muted-foreground";
  if (v >= 0.8) return "bg-pass/10 text-pass";
  if (v < 0.5) return "bg-fail/10 text-fail";
  return "bg-amber-400/15 text-amber-200";
}

export function BenchmarkClient() {
  const [data, setData] = useState<BenchResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [metric, setMetric] = useState<string | null>(null);
  const [flatSort, setFlatSort] = useState<{ key: string; dir: SortDir }>({ key: "system", dir: "asc" });
  const [pqSort, setPqSort] = useState<{ key: string; dir: SortDir }>({ key: "gain", dir: "desc" });
  const [pqLang, setPqLang] = useState("all");
  const [selected, setSelected] = useState<string | null>(null);
  const [detail, setDetail] = useState<ResultsPayload | null>(null);
  const detailRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    getJson<BenchResponse>("/api/benchmark")
      .then(setData)
      .catch((e: Error) => setError(e.message));
  }, []);

  useEffect(() => {
    if (!selected) return;
    let cancelled = false;
    getJson<ResultsPayload>(`/api/results?id=${encodeURIComponent(selected)}`)
      .then((r) => {
        if (cancelled) return;
        setDetail(r);
        requestAnimationFrame(() => detailRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }));
      })
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [selected]);

  const metrics = useMemo(() => (data?.metrics ?? []).filter((m) => m !== "n_queries"), [data]);
  const activeMetric = metric ?? metrics[0] ?? null;
  const languages = useMemo(() => {
    const s = new Set((data?.rows ?? []).map((r) => r.language));
    return LANG_ORDER.filter((l) => s.has(l)).concat([...s].filter((l) => !LANG_ORDER.includes(l)));
  }, [data]);
  const systems = useMemo(() => {
    const s = new Set((data?.rows ?? []).map((r) => r.system));
    return [...s].sort();
  }, [data]);

  const cell = (system: string, lang: string, m: string) => {
    const r = data?.rows.find((x) => x.system === system && x.language === lang);
    const v = r?.[m];
    return typeof v === "number" ? v : null;
  };
  const best = (lang: string, m: string) => {
    const vals = systems.map((s) => cell(s, lang, m)).filter((v): v is number => v !== null);
    if (vals.length < 2) return null;
    return lowerIsBetter(m) ? Math.min(...vals) : Math.max(...vals);
  };

  const flatRows = useMemo(() => {
    const rows = [...(data?.rows ?? [])];
    const { key, dir } = flatSort;
    const sign = dir === "asc" ? 1 : -1;
    rows.sort((a: BenchmarkRow, b: BenchmarkRow) => {
      if (key === "language") return sign * (LANG_ORDER.indexOf(a.language) - LANG_ORDER.indexOf(b.language));
      const av = a[key];
      const bv = b[key];
      if (typeof av === "number" && typeof bv === "number") return sign * (av - bv);
      if (av == null) return 1;
      if (bv == null) return -1;
      return sign * String(av).localeCompare(String(bv)) || LANG_ORDER.indexOf(a.language) - LANG_ORDER.indexOf(b.language);
    });
    return rows;
  }, [data, flatSort]);

  const pqRows = useMemo(() => {
    const rows = (data?.perQuery ?? []).filter((q) => pqLang === "all" || q.language === pqLang);
    const val = (q: PerQuery, key: string): number | string => {
      if (key === "gain") return (q.systems.C?.sat5 ?? 0) - (q.systems.B?.sat5 ?? 0);
      if (key === "text" || key === "id" || key === "language") return q[key];
      const s = key as SystemId;
      return q.systems[s]?.sat5 ?? -1;
    };
    const sign = pqSort.dir === "asc" ? 1 : -1;
    return [...rows].sort((a, b) => {
      const av = val(a, pqSort.key);
      const bv = val(b, pqSort.key);
      return typeof av === "number" && typeof bv === "number"
        ? sign * (av - bv)
        : sign * String(av).localeCompare(String(bv));
    });
  }, [data, pqSort, pqLang]);

  const toggle = (cur: { key: string; dir: SortDir }, key: string, set: (v: { key: string; dir: SortDir }) => void) =>
    set({ key, dir: cur.key === key && cur.dir === "desc" ? "asc" : "desc" });

  if (error) return <p className="mx-auto max-w-6xl p-6 text-sm text-fail">{error}</p>;
  if (!data) return <p className="mx-auto max-w-6xl p-6 text-sm text-muted-foreground">Loading benchmark…</p>;

  return (
    <div className="mx-auto max-w-[1500px] space-y-8 px-4 py-6 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="space-y-1">
          <h1 className="text-2xl font-semibold tracking-tight">Benchmark</h1>
          <p className="max-w-3xl text-sm text-muted-foreground">
            Three systems on the same multilingual shopping requests. Click a column to sort and a query to compare
            the three ranked lists side by side.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          metrics <SourceBadge source={data.source} /> constraints <SourceBadge source={data.constraintSource} />
          runs {SYSTEMS.map((s) => <SourceBadge key={s} source={data.runSources[s]} className="ml-0.5" />)}
        </div>
      </div>
      {data.notes && (
        <p className="rounded-md border bg-muted/40 px-3 py-2 text-xs text-muted-foreground">{data.notes}</p>
      )}

      {data.rows.length === 0 ? (
        <Card>
          <CardContent className="py-10 text-center text-sm text-muted-foreground">
            No benchmark results yet. Run the evaluation to write <code>eval/results/benchmark.json</code>.
          </CardContent>
        </Card>
      ) : (
        <>
          {/* -------- matrix: system × language for one metric -------- */}
          <Card>
            <CardHeader>
              <CardTitle>System × language</CardTitle>
              <CardDescription>
                60-query dev set with the first version of C (v1); the current C (Catalog+ v3) is reported on the locked test set on the home
                page and in the README. Best value per language is highlighted.
              </CardDescription>
              <div className="flex flex-wrap gap-1 pt-2">
                {metrics.map((m) => (
                  <button
                    key={m}
                    onClick={() => setMetric(m)}
                    className={cn(
                      "rounded-full border px-2.5 py-1 text-xs transition-colors",
                      activeMetric === m ? "border-foreground bg-foreground text-background" : "hover:bg-muted",
                    )}
                  >
                    {metricLabel(m)}
                  </button>
                ))}
              </div>
            </CardHeader>
            <CardContent>
              {activeMetric && (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>System</TableHead>
                      {languages.map((l) => (
                        <TableHead key={l} className="text-right">
                          {LANGUAGE_LABEL[l] ?? l}
                        </TableHead>
                      ))}
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {systems.map((s) => (
                      <TableRow key={s}>
                        <TableCell className="font-medium">
                          <span className="mr-2 font-mono text-muted-foreground">{s}</span>
                          {data.systems[s] ?? SYSTEM_LABEL[s as SystemId] ?? s}
                        </TableCell>
                        {languages.map((l) => {
                          const v = cell(s, l, activeMetric);
                          const isBest = v !== null && v === best(l, activeMetric);
                          return (
                            <TableCell
                              key={l}
                              className={cn("text-right tabular-nums", isBest && "font-semibold text-brand")}
                            >
                              {formatMetric(activeMetric, v)}
                            </TableCell>
                          );
                        })}
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            </CardContent>
          </Card>

          {/* -------- flat, sortable: every metric -------- */}
          <Card>
            <CardHeader>
              <CardTitle>All metrics</CardTitle>
              <CardDescription>Every metric in the results file, one row per system and language.</CardDescription>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <SortHead label="System" active={flatSort.key === "system"} dir={flatSort.dir} onClick={() => toggle(flatSort, "system", setFlatSort)} />
                    <SortHead label="Language" active={flatSort.key === "language"} dir={flatSort.dir} onClick={() => toggle(flatSort, "language", setFlatSort)} />
                    {data.metrics.map((m) => (
                      <SortHead
                        key={m}
                        label={metricLabel(m)}
                        className="text-right"
                        active={flatSort.key === m}
                        dir={flatSort.dir}
                        onClick={() => toggle(flatSort, m, setFlatSort)}
                      />
                    ))}
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {flatRows.map((r) => (
                    <TableRow key={`${r.system}-${r.language}`}>
                      <TableCell className="font-medium">
                        <span className="mr-2 font-mono text-muted-foreground">{r.system}</span>
                        {data.systems[r.system] ?? SYSTEM_LABEL[r.system as SystemId] ?? ""}
                      </TableCell>
                      <TableCell>{LANGUAGE_LABEL[r.language] ?? r.language}</TableCell>
                      {data.metrics.map((m) => {
                        const v = typeof r[m] === "number" ? (r[m] as number) : null;
                        const isBest = m !== "n_queries" && v !== null && v === best(r.language, m);
                        return (
                          <TableCell key={m} className={cn("text-right tabular-nums", isBest && "font-semibold text-brand")}>
                            {formatMetric(m, v)}
                          </TableCell>
                        );
                      })}
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </>
      )}

      {/* -------- per-query drill-down -------- */}
      <Card>
        <CardHeader>
          <CardTitle>Per query</CardTitle>
          <CardDescription>
            Constraint satisfaction of the top 5 results per system. Sorted by AgentShelf&apos;s gain over the raw
            Catalog by default. Click a row to see the three lists.
          </CardDescription>
          <div className="flex flex-wrap gap-1 pt-2">
            {LANG_ORDER.map((l) => (
              <button
                key={l}
                onClick={() => setPqLang(l)}
                className={cn(
                  "rounded-full border px-2.5 py-1 text-xs",
                  pqLang === l ? "border-foreground bg-foreground text-background" : "hover:bg-muted",
                )}
              >
                {LANGUAGE_LABEL[l]}
              </button>
            ))}
          </div>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <Table>
            <TableHeader>
              <TableRow>
                <SortHead label="Query" active={pqSort.key === "text"} dir={pqSort.dir} onClick={() => toggle(pqSort, "text", setPqSort)} />
                <SortHead label="Lang" active={pqSort.key === "language"} dir={pqSort.dir} onClick={() => toggle(pqSort, "language", setPqSort)} />
                {SYSTEMS.map((s) => (
                  <SortHead key={s} label={s} className="text-right" active={pqSort.key === s} dir={pqSort.dir} onClick={() => toggle(pqSort, s, setPqSort)} />
                ))}
                <SortHead label="C − B" className="text-right" active={pqSort.key === "gain"} dir={pqSort.dir} onClick={() => toggle(pqSort, "gain", setPqSort)} />
              </TableRow>
            </TableHeader>
            <TableBody>
              {pqRows.map((q) => {
                const gain = (q.systems.C?.sat5 ?? 0) - (q.systems.B?.sat5 ?? 0);
                return (
                  <TableRow
                    key={q.id}
                    onClick={() => setSelected(q.id)}
                    className={cn("cursor-pointer", selected === q.id && "bg-muted")}
                  >
                    <TableCell className="max-w-md">
                      <div className="truncate">{q.text}</div>
                      <div className="font-mono text-[11px] text-muted-foreground">{q.id}</div>
                    </TableCell>
                    <TableCell className="text-muted-foreground">{q.language}</TableCell>
                    {SYSTEMS.map((s) => {
                      const v = q.systems[s]?.sat5;
                      return (
                        <TableCell key={s} className="text-right">
                          <span className={cn("rounded px-1.5 py-0.5 tabular-nums", satClass(v))}>
                            {v == null ? "—" : `${Math.round(v * 100)}%`}
                          </span>
                        </TableCell>
                      );
                    })}
                    <TableCell
                      className={cn(
                        "text-right font-medium tabular-nums",
                        gain > 0 ? "text-pass" : gain < 0 ? "text-fail" : "text-muted-foreground",
                      )}
                    >
                      {gain > 0 ? "+" : ""}
                      {Math.round(gain * 100)} pp
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {selected && detail && (
        <div ref={detailRef} className="scroll-mt-20 space-y-4">
          <div className="flex items-center gap-2">
            <h2 className="text-lg font-semibold">“{detail.query?.text}”</h2>
            <span className="font-mono text-xs text-muted-foreground">{detail.query?.id}</span>
            <Button
              variant="ghost"
              size="icon-sm"
              className="ml-auto"
              aria-label="Close"
              onClick={() => {
                setSelected(null);
                setDetail(null);
              }}
            >
              <XIcon />
            </Button>
          </div>
          <IntentView intent={detail.intent} source={detail.intentSource} gold={detail.query?.gold_intent} />
          <ResultsColumns systems={detail.systems} sources={detail.sources} intent={detail.intent} />
        </div>
      )}
    </div>
  );
}
