import { checkConstraints, constraintChips } from "@/lib/constraints";
import { searchText } from "@/lib/results";
import type { Intent, RankedItem } from "@/lib/types";

/**
 * One agent turn: shopper message → intent tool → catalog search (system C) → reply.
 * The tool trace is returned so the UI can show what the agent did.
 */
function reply(lang: string, n: number, intent: Intent | null): string {
  const chips = constraintChips(intent).join(" · ");
  const cat = intent?.category ?? "products";
  switch (lang) {
    case "yue":
      return n
        ? `搵到 ${n} 款啱你要求嘅${cat === "sneakers" ? "波鞋" : "貨品"}${chips ? `（${chips}）` : ""}。想加邊對入購物車？話我知尺碼就得，例如「加 8 號入購物車」。`
        : "暫時搵唔到完全符合條件嘅貨品，試吓放寬少少條件？";
    case "zh":
      return n
        ? `找到 ${n} 件符合条件的商品${chips ? `（${chips}）` : ""}。想把哪一件加入购物车？告诉我尺码即可，例如“加 8 码到购物车”。`
        : "暂时没有找到完全符合条件的商品，要不要放宽一些条件？";
    default:
      return n
        ? `Found ${n} ${cat} that meet your constraints${chips ? ` (${chips})` : ""}. Want one in your cart? Say e.g. "add size 8 to cart".`
        : "I couldn't find anything that meets every constraint. Want to relax one?";
  }
}

export async function POST(req: Request) {
  let message = "";
  try {
    const body = (await req.json()) as { message?: unknown };
    message = typeof body.message === "string" ? body.message.trim() : "";
  } catch {
    // validated below
  }
  if (!message) return Response.json({ error: "body must be {\"message\": \"...\"}" }, { status: 400 });
  if (message.length > 500) return Response.json({ error: "message too long" }, { status: 400 });

  const t0 = Date.now();
  const res = await searchText(message);
  const intent = res.intent;
  const c = res.systems.C ?? res.systems.B;
  const ranked: RankedItem[] = c?.ranked ?? [];
  const withChecks = ranked.map((p) => ({ ...p, constraints: checkConstraints(p, intent) }));
  const passing = withChecks.filter((p) => p.constraints.ok);
  const products = (passing.length ? passing : withChecks).slice(0, 4);
  const lang = intent?.language ?? res.query?.language ?? "en";
  const lat = c?.latency_ms ?? {};
  // only show step timings measured for *this* request; saved runs carry benchmark-time numbers
  const isLive = res.mode === "live";
  const recorded = (v: number | null | undefined) => (!isLive && v != null ? ` · recorded at benchmark time: ${Math.round(v)} ms` : "");

  const steps = [
    {
      tool: "parse_intent",
      label: "Intent layer",
      detail: res.intentSource,
      ms: isLive ? (lat.intent ?? null) : null,
      output: intent,
    },
    {
      tool: "search_catalog",
      label: "Shop MCP search_catalog",
      detail:
        (c?.catalog_query ? JSON.stringify(c.catalog_query) : isLive ? "live Shop Catalog call" : "precomputed run (system C)") +
        (isLive && lat.catalog == null ? " · served from the response cache" : recorded(lat.catalog)),
      ms: isLive ? (lat.catalog ?? null) : null,
      output: { candidates: ranked.length },
    },
    {
      tool: "rerank_and_filter",
      label: "Re-rank + constraint filter",
      detail: `${passing.length} of ${ranked.length} candidates pass every constraint · showing top ${products.length}${recorded(lat.rerank)}`,
      ms: isLive ? (lat.rerank ?? null) : null,
      output: null,
    },
  ];

  return Response.json({
    reply: res.mode === "none" ? res.note ?? "Live search could not complete. Please try again." : reply(lang, passing.length ? products.length : 0, intent),
    language: lang,
    intent,
    products,
    steps: res.mode === "none" ? [] : steps,
    mode: res.mode,
    note: res.note,
    trace: res.trace,
    ms: Date.now() - t0,
  });
}
