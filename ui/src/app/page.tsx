import { ArrowRightIcon, BarChart3Icon, BotIcon, SearchIcon } from "lucide-react";
import Link from "next/link";
import { connection } from "next/server";
import { Suspense } from "react";

import { SourceBadge } from "@/components/source-badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { loadBenchmark, loadLockedTest, loadQueries } from "@/lib/data";
import { formatMetric, metricLabel } from "@/lib/format";
import type { BenchmarkRow } from "@/lib/types";
import { cn } from "@/lib/utils";

export default function Home() {
  return (
    <div className="mx-auto max-w-6xl space-y-14 px-4 py-14 sm:px-6">
      <section className="space-y-6">
        <p className="text-sm font-medium text-brand">Multilingual shopping-intent search · benchmark · agent</p>
        <h1 className="max-w-4xl text-4xl font-semibold tracking-tight text-balance sm:text-5xl">
          Do AI shopping agents understand what shoppers mean, in every language they speak?
        </h1>
        <p className="max-w-3xl text-lg leading-relaxed text-muted-foreground text-pretty">
          AgentShelf runs on a real, live product catalog through the Shop MCP server. It sends realistic shopping
          requests in English, Mandarin, Cantonese and code-mixed speech (<span lang="zh-HK">“black 波鞋 under $100”</span>)
          to three systems: plain keyword search, Catalog search as-is, and Catalog search plus an{" "}
          <strong className="font-medium text-foreground">intent layer</strong> that turns the request into structured
          filters and re-ranks the results. It reports ranking quality, constraint satisfaction, latency and cost per
          query, and the whole thing runs as an agent you can talk to.
        </p>
        <div className="flex flex-wrap gap-3">
          <Link href="/search" className={cn(buttonVariants({ size: "lg" }), "h-10 px-4")}>
            Try search <ArrowRightIcon />
          </Link>
          <Link href="/agent" className={cn(buttonVariants({ variant: "outline", size: "lg" }), "h-10 px-4")}>
            Talk to the agent
          </Link>
        </div>
      </section>

      <Suspense fallback={<HeadlineSkeleton />}>
        <Headlines />
      </Suspense>

      <section className="grid gap-4 md:grid-cols-3">
        {[
          {
            href: "/search",
            icon: SearchIcon,
            title: "Search",
            text: "Pick any benchmark query or type your own. See the parsed intent and the three systems' results side by side with pass/fail constraint badges.",
          },
          {
            href: "/benchmark",
            icon: BarChart3Icon,
            title: "Benchmark",
            text: "Metrics by system and language, sortable. Drill into any query to see where the raw Catalog misses the shopper's constraints.",
          },
          {
            href: "/agent",
            icon: BotIcon,
            title: "Agent",
            text: "Chat in Cantonese: 我想要一對黑色波鞋，一百蚊以下，唔要皮. Intent → results → add to cart. Stops before checkout.",
          },
        ].map((c) => (
          <Link key={c.href} href={c.href} className="group">
            <Card className="h-full transition-shadow group-hover:shadow-md">
              <CardHeader>
                <c.icon className="mb-2 size-5 text-brand" />
                <CardTitle className="flex items-center gap-1">
                  {c.title}
                  <ArrowRightIcon className="size-4 opacity-0 transition-opacity group-hover:opacity-100" />
                </CardTitle>
                <CardDescription className="leading-relaxed" lang="zh-HK">
                  {c.text}
                </CardDescription>
              </CardHeader>
            </Card>
          </Link>
        ))}
      </section>

      <section className="space-y-3">
        <h2 className="text-sm font-semibold tracking-wide text-muted-foreground uppercase">How it works</h2>
        <ol className="grid gap-3 text-sm md:grid-cols-4">
          {[
            ["Intent layer", "A parser (rule-based by default, LLM optional) turns the request into JSON: category, colour, size, price range, exclusions, language."],
            ["Normalize", "The intent becomes an English Catalog query plus price filters."],
            ["Retrieve + re-rank", "search_catalog candidates are re-ranked with a multilingual cross-encoder."],
            ["Constrain", "Hard checks on price (in CAD), colour, size and exclusions such as “唔要皮” (no leather)."],
          ].map(([t, d], i) => (
            <li key={t} className="rounded-lg border p-4">
              <div className="mb-1 font-mono text-xs text-muted-foreground">0{i + 1}</div>
              <div className="font-medium">{t}</div>
              <p className="mt-1 text-muted-foreground" lang="zh-HK">
                {d}
              </p>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}

function HeadlineSkeleton() {
  return (
    <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {Array.from({ length: 4 }).map((_, i) => (
        <Skeleton key={i} className="h-28 rounded-xl" />
      ))}
    </section>
  );
}

async function Headlines() {
  await connection();
  const [bench, { queries, source: qSource }, locked] = await Promise.all([loadBenchmark(), loadQueries(), loadLockedTest()]);
  const langs = new Set(queries.map((q) => q.language));
  const get = (s: string, m: string): number | null => {
    const r = bench.rows.find((x: BenchmarkRow) => x.system === s && x.language === "all");
    const v = r?.[m];
    return typeof v === "number" ? v : null;
  };
  // headline metric: NDCG@10 if the eval has produced it, else constraint satisfaction
  const main = ["ndcg@10", "constraint_sat@5"].find((m) => get("C", m) !== null) ?? null;
  const latency = ["latency_p50_ms", "p50_ms"].find((m) => get("C", m) !== null) ?? null;
  const cost = ["cost_per_1k_usd"].find((m) => get("C", m) !== null) ?? null;
  const nBench = get("C", "n_queries");

  const stats: { label: string; value: string; sub: string }[] = [
    {
      label: "Queries",
      value: queries.filter((q) => q.source !== "demo").length.toLocaleString(),
      sub: `${langs.size} language groups: EN · 普通话 · 粵語 · mixed`,
    },
  ];
  if (locked) {
    // The current system (Catalog+ v3) is reported on the locked test set, as in the README.
    const f = (v: number) => v.toFixed(3);
    stats.push(
      { label: "NDCG@10 · AgentShelf (locked test)", value: f(locked.C.ndcg), sub: `vs ${f(locked.B.ndcg)} for Shopify Catalog search` },
      { label: "Success@5 · AgentShelf", value: `${(locked.C.succ * 100).toFixed(1)}%`, sub: `vs ${(locked.B.succ * 100).toFixed(1)}% for Catalog search` },
      { label: "P@5 · AgentShelf", value: f(locked.C.p5), sub: `vs ${f(locked.B.p5)} for Catalog search` },
    );
  } else if (main) {
    const b = get("B", main);
    const c = get("C", main);
    stats.push({
      label: `${metricLabel(main)} · AgentShelf`,
      value: formatMetric(main, c),
      sub: `vs ${formatMetric(main, b)} for the raw Catalog query`,
    });
    const a = get("A", main);
    if (a !== null) stats.push({ label: `${metricLabel(main)} · keyword`, value: formatMetric(main, a), sub: "plain keyword baseline" });
  }
  if (latency) stats.push({ label: "p50 latency · AgentShelf", value: formatMetric(latency, get("C", latency)), sub: "end to end, per query" });
  if (cost && stats.length < 5) stats.push({ label: "Cost / 1k queries", value: formatMetric(cost, get("C", cost)), sub: "intent + search + re-rank" });

  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
        Headline numbers
        <SourceBadge source={bench.source} />
        {locked ? (
          <span>· locked test set: {locked.n} unseen Mandarin, Cantonese and mixed queries, judged blind</span>
        ) : (
          nBench !== null && <span>· benchmark over {nBench} queries</span>
        )}
        {qSource === "fixture" && <span>· query set from fixtures</span>}
      </div>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {stats.slice(0, 4).map((s) => (
          <Card key={s.label}>
            <CardContent className="space-y-1 pt-1">
              <div className="text-xs text-muted-foreground">{s.label}</div>
              <div className="text-3xl font-semibold tracking-tight tabular-nums">{s.value}</div>
              <div className="text-xs text-muted-foreground" lang="zh-HK">
                {s.sub}
              </div>
            </CardContent>
          </Card>
        ))}
      </div>
    </section>
  );
}
