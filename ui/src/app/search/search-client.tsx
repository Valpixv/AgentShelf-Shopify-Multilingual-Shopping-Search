"use client";

import { Loader2Icon, SearchIcon } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { IntentView } from "@/components/intent-view";
import { ResultsColumns } from "@/components/results-columns";
import { SourceBadge } from "@/components/source-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  getJson,
  postJson,
  TAG_LABEL,
  tagList,
  type QueriesResponse,
  type QueryLite,
  type SearchResponse,
} from "@/lib/client";
import { LANGUAGE_LABEL, LANGUAGES, type ResultsPayload } from "@/lib/types";
import { cn } from "@/lib/utils";

const EXAMPLES = [
  "black sneakers under $100, no leather",
  "我想買件適合婚禮嘅淺色褸",
  "送俾阿媽嘅 birthday gift, budget 50",
  "black 波鞋 under $100",
];

export function SearchClient() {
  const router = useRouter();
  const params = useSearchParams();
  const selectedId = params.get("q");

  const [data, setData] = useState<QueriesResponse | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [lang, setLang] = useState<string>("all");
  const [tag, setTag] = useState<string>("any");
  const [onlyWithResults, setOnlyWithResults] = useState(true);
  const [filter, setFilter] = useState("");

  const [typed, setTyped] = useState("");
  const [result, setResult] = useState<SearchResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getJson<QueriesResponse>("/api/queries")
      .then(setData)
      .catch((e: Error) => setLoadError(e.message));
  }, []);

  // ?q= is a benchmark query id; anything else (e.g. a shared link with free text) runs as a live search
  const knownId = !selectedId || !data || data.queries.some((q) => q.id === selectedId);
  // load the selected precomputed query (or default to the first one that has results)
  const effectiveId = knownId ? (selectedId ?? data?.queries.find((q) => q.has_results)?.id ?? null) : null;
  useEffect(() => {
    if (!data || knownId || !selectedId) return;
    void runTyped(selectedId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data, knownId, selectedId]);
  useEffect(() => {
    if (!effectiveId || !data) return;
    let cancelled = false;
    Promise.resolve()
      .then(() => {
        setBusy(true);
        setError(null);
        return getJson<ResultsPayload>(`/api/results?id=${encodeURIComponent(effectiveId)}`);
      })
      .then((r) => !cancelled && setResult(r))
      .catch((e: Error) => !cancelled && setError(e.message))
      .finally(() => !cancelled && setBusy(false));
    return () => {
      cancelled = true;
    };
  }, [effectiveId, data]);

  const allTags = useMemo(() => {
    const s = new Set<string>();
    for (const q of data?.queries ?? []) for (const t of tagList(q.tags)) s.add(t);
    return [...s].sort();
  }, [data]);

  const filtered = useMemo(() => {
    const f = filter.trim().toLowerCase();
    return (data?.queries ?? []).filter(
      (q) =>
        (lang === "all" || q.language === lang) &&
        (tag === "any" || tagList(q.tags).includes(tag)) &&
        (!onlyWithResults || q.has_results) &&
        (!f || q.text.toLowerCase().includes(f) || q.id.includes(f)),
    );
  }, [data, lang, tag, onlyWithResults, filter]);

  const counts = useMemo(() => {
    const c: Record<string, number> = { all: 0 };
    for (const q of data?.queries ?? []) {
      if (onlyWithResults && !q.has_results) continue;
      c.all++;
      c[q.language] = (c[q.language] ?? 0) + 1;
    }
    return c;
  }, [data, onlyWithResults]);

  function pick(q: QueryLite) {
    if (q.id === effectiveId) {
      // same URL: reload explicitly (e.g. after a typed search replaced the view)
      setBusy(true);
      getJson<ResultsPayload>(`/api/results?id=${encodeURIComponent(q.id)}`)
        .then(setResult)
        .catch((e: Error) => setError(e.message))
        .finally(() => setBusy(false));
      return;
    }
    router.replace(`/search?q=${encodeURIComponent(q.id)}`, { scroll: false });
  }

  async function runTyped(text: string) {
    const t = text.trim();
    if (!t) return;
    setTyped(t);
    setBusy(true);
    setError(null);
    try {
      const r = await postJson<SearchResponse>("/api/search", { text: t });
      setResult(r);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const goldIntent = result?.query?.gold_intent ?? null;

  return (
    <div className="mx-auto grid max-w-[1500px] gap-6 px-4 py-6 sm:px-6 lg:grid-cols-[320px_1fr]">
      {/* ---------- query picker ---------- */}
      <aside className="space-y-3 lg:sticky lg:top-20 lg:h-[calc(100vh-6rem)] lg:overflow-hidden">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold">Benchmark queries</h2>
          {data && <SourceBadge source={data.source} />}
        </div>
        <div className="flex flex-wrap gap-1">
          {["all", ...LANGUAGES].map((l) => (
            <button
              key={l}
              onClick={() => setLang(l)}
              className={cn(
                "rounded-full border px-2.5 py-1 text-xs transition-colors",
                lang === l ? "border-foreground bg-foreground text-background" : "hover:bg-muted",
              )}
            >
              {LANGUAGE_LABEL[l]} <span className="opacity-60">{counts[l] ?? 0}</span>
            </button>
          ))}
        </div>
        <div className="flex gap-2">
          <select
            value={tag}
            onChange={(e) => setTag(e.target.value)}
            aria-label="Filter by tag"
            className="h-8 flex-1 rounded-lg border bg-background px-2 text-sm"
          >
            <option value="any">Any tag</option>
            {allTags.map((t) => (
              <option key={t} value={t}>
                {TAG_LABEL[t] ?? t}
              </option>
            ))}
          </select>
          <Input
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder="Filter…"
            className="h-8 flex-1"
          />
        </div>
        <label className="flex items-center gap-2 text-xs text-muted-foreground">
          <input
            type="checkbox"
            checked={onlyWithResults}
            onChange={(e) => setOnlyWithResults(e.target.checked)}
          />
          Only queries with precomputed results
        </label>
        <ul className="max-h-[50vh] space-y-1 overflow-y-auto pr-1 lg:max-h-[calc(100%-10.5rem)]">
          {loadError && <li className="text-sm text-fail">{loadError}</li>}
          {!data && !loadError && <li className="text-sm text-muted-foreground">Loading queries…</li>}
          {data && filtered.length === 0 && <li className="text-sm text-muted-foreground">No queries match.</li>}
          {filtered.map((q) => (
            <li key={q.id}>
              <button
                onClick={() => pick(q)}
                className={cn(
                  "w-full rounded-lg border px-3 py-2 text-left transition-colors hover:bg-muted",
                  effectiveId === q.id && result?.mode !== "live" && result?.mode !== "nearest"
                    ? "border-foreground/40 bg-muted"
                    : "border-transparent",
                )}
              >
                <div className="text-sm leading-snug">{q.text}</div>
                <div className="mt-1 flex flex-wrap items-center gap-1 text-[11px] text-muted-foreground">
                  <span className="font-mono">{q.id}</span>
                  <span>· {q.language}</span>
                  {tagList(q.tags).map((t) => (
                    <span key={t} className="rounded bg-muted px-1">
                      {TAG_LABEL[t] ?? t}
                    </span>
                  ))}
                  {!q.has_results && <span className="text-amber-300">· no results yet</span>}
                </div>
              </button>
            </li>
          ))}
        </ul>
      </aside>

      {/* ---------- results ---------- */}
      <div className="min-w-0 space-y-5">
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            void runTyped(typed);
          }}
        >
          <div className="relative flex-1">
            <SearchIcon className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
              placeholder="Type any request: English, 普通话, 粵語 or mixed…"
              className="h-10 pl-9 text-base"
              lang="zh-HK"
            />
          </div>
          <Button type="submit" size="lg" className="h-10 px-4" disabled={busy || !typed.trim()}>
            {busy ? <Loader2Icon className="animate-spin" /> : null}
            Search
          </Button>
        </form>
        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          <span className="text-muted-foreground">Try:</span>
          {EXAMPLES.map((ex) => (
            <button
              key={ex}
              onClick={() => void runTyped(ex)}
              className="rounded-full border px-2.5 py-1 hover:bg-muted"
            >
              {ex}
            </button>
          ))}
        </div>

        {busy && (
          <p role="status" className="text-sm text-muted-foreground">
            Loading results. A new search fetches catalog products and ranks them on this computer;
            the first request can take longer while the model loads.
          </p>
        )}
        {error && <p role="alert" className="rounded-md border border-fail/30 bg-fail/5 p-3 text-sm text-fail">{error}</p>}

        {result && (
          <div className={cn("space-y-4 transition-opacity", busy && "opacity-50")}>
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-xl font-semibold tracking-tight">“{result.query?.text ?? typed}”</h1>
                {result.query?.language && <Badge variant="secondary">{LANGUAGE_LABEL[result.query.language]}</Badge>}
                {result.mode === "live" && <Badge className="bg-brand text-brand-foreground">live pipeline</Badge>}
              </div>
              {result.note && (
                <p className="rounded-md border border-amber-500/30 bg-amber-400/10 px-3 py-2 text-xs text-amber-100">
                  {result.note}
                </p>
              )}
              {result.trace && result.trace.length > 0 && (
                <details className="text-xs text-muted-foreground">
                  <summary className="cursor-pointer">How this was answered</summary>
                  <ul className="mt-1 list-disc pl-5 font-mono">
                    {result.trace.map((t, i) => (
                      <li key={i}>{t}</li>
                    ))}
                  </ul>
                </details>
              )}
            </div>
            <IntentView intent={result.intent} source={result.intentSource} gold={goldIntent} />
            <ResultsColumns systems={result.systems} sources={result.sources} intent={result.intent} />
          </div>
        )}
      </div>
    </div>
  );
}
