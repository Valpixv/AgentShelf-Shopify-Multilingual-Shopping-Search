"use client";

import {
  BotIcon,
  CheckCircle2Icon,
  Loader2Icon,
  PlayIcon,
  SendIcon,
  ShieldCheckIcon,
  ShoppingCartIcon,
  UserIcon,
  WrenchIcon,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { IntentView } from "@/components/intent-view";
import { ProductCard } from "@/components/product-card";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { postJson } from "@/lib/client";
import type { ConstraintResult, Intent, RankedItem } from "@/lib/types";
import { cn } from "@/lib/utils";

type Product = RankedItem & { constraints: ConstraintResult };

interface AgentStep {
  tool: string;
  label: string;
  detail: string;
  ms: number | null;
  output: unknown;
}

interface AgentResponse {
  reply: string;
  language: string;
  intent: Intent | null;
  products: Product[];
  steps: AgentStep[];
  mode: string;
  note?: string;
  trace?: string[];
  ms: number;
}

interface CartResponse {
  status: "demo" | "created" | "error";
  message: string;
  detail?: string;
  would_call?: unknown;
  cart?: unknown;
}

type Msg =
  | { id: number; role: "user"; text: string }
  | { id: number; role: "agent"; data: AgentResponse }
  | { id: number; role: "cart"; product: Product; size: string | null; data: CartResponse }
  | { id: number; role: "error"; text: string };
type NewMsg = Msg extends infer M ? (M extends Msg ? Omit<M, "id"> : never) : never;

const DEMO_MESSAGE = "我想要一對黑色波鞋，一百蚊以下，唔要皮";
const DEMO_FOLLOWUP = "加 8 號入購物車";
const SUGGESTIONS = [DEMO_MESSAGE, "black sneakers under $100, no leather", "送俾阿媽嘅 birthday gift, budget 50"];

const CART_RE = /(cart|購物車|购物车|落單|落单|加入|^加\s|^add\b)/i;
const SIZE_RE = /size\s*(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*(?:號|号|碼|码)/i;
const ORDINALS: Record<string, number> = { 一: 1, 二: 2, 三: 3, 四: 4, first: 1, second: 2, third: 3, fourth: 4 };

function pickIndex(text: string): number {
  const hash = text.match(/#\s*(\d)/);
  if (hash) return Number(hash[1]) - 1;
  const zh = text.match(/第\s*([一二三四1-4])/);
  if (zh) return (ORDINALS[zh[1]] ?? Number(zh[1])) - 1;
  const en = text.toLowerCase().match(/\b(first|second|third|fourth)\b/);
  if (en) return ORDINALS[en[1]] - 1;
  return 0;
}

let nextId = 1;

export function AgentChat() {
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy]);

  const push = (m: NewMsg) => setMessages((ms) => [...ms, { ...m, id: nextId++ } as Msg]);

  function lastProducts(ms: Msg[]): Product[] {
    for (let i = ms.length - 1; i >= 0; i--) {
      const m = ms[i];
      if (m.role === "agent" && m.data.products.length) return m.data.products;
    }
    return [];
  }

  async function addToCart(product: Product, size: string | null) {
    setBusy(true);
    try {
      const data = await postJson<CartResponse>("/api/cart", {
        product_id: product.product_id,
        variant_id: product.variant_id,
        shop_domain: product.shop_domain,
        title: product.title,
        quantity: 1,
        size,
      }).catch((e: Error) => ({ status: "error" as const, message: e.message }));
      push({ role: "cart", product, size, data });
    } finally {
      setBusy(false);
    }
  }

  async function send(text: string, history: Msg[] = messages): Promise<AgentResponse | null> {
    const t = text.trim();
    if (!t || busy) return null;
    setInput("");
    push({ role: "user", text: t });

    const products = lastProducts(history);
    if (products.length && CART_RE.test(t)) {
      const idx = Math.min(pickIndex(t), products.length - 1);
      const m = t.match(SIZE_RE);
      await addToCart(products[idx], m ? (m[1] ?? m[2]) : null);
      return null;
    }

    setBusy(true);
    try {
      const data = await postJson<AgentResponse>("/api/agent", { message: t });
      push({ role: "agent", data });
      return data;
    } catch (e) {
      push({ role: "error", text: (e as Error).message });
      return null;
    } finally {
      setBusy(false);
    }
  }

  async function playDemo() {
    setMessages([]);
    const data = await send(DEMO_MESSAGE, []);
    if (!data?.products.length) return;
    await new Promise((r) => setTimeout(r, 900));
    push({ role: "user", text: DEMO_FOLLOWUP });
    const m = DEMO_FOLLOWUP.match(SIZE_RE);
    await addToCart(data.products[0], m ? (m[1] ?? m[2]) : null);
  }

  return (
    <div className="mx-auto flex max-w-4xl flex-col px-4 py-6 sm:px-6" style={{ minHeight: "calc(100vh - 8rem)" }}>
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Shopping agent</h1>
          <p className="text-sm text-muted-foreground">
            Ask in English, 普通话, 粵語 or a mix. The agent parses your intent, searches the catalog, filters by your
            constraints, and can build a cart.
          </p>
        </div>
        <Button variant="outline" onClick={() => void playDemo()} disabled={busy}>
          <PlayIcon /> Play Cantonese demo
        </Button>
      </div>
      <div className="mb-4 flex items-center gap-2 rounded-lg border bg-muted/40 px-3 py-2 text-xs text-muted-foreground">
        <ShieldCheckIcon className="size-4 shrink-0 text-pass" />
        Tools available: <code>parse_intent</code>, <code>search_catalog</code>, <code>create_cart</code>. The agent
        never calls checkout or payment tools.
      </div>

      <div className="flex-1 space-y-5 pb-4">
        {messages.length === 0 && (
          <div className="rounded-xl border border-dashed p-8 text-center">
            <BotIcon className="mx-auto mb-3 size-8 text-muted-foreground" />
            <p className="mb-4 text-sm text-muted-foreground">Try one of these:</p>
            <div className="flex flex-wrap justify-center gap-2">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  onClick={() => void send(s)}
                  className="rounded-full border bg-background px-3 py-1.5 text-sm hover:bg-muted"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m) => {
          if (m.role === "user") {
            return (
              <div key={m.id} className="flex justify-end gap-2">
                <div className="max-w-[80%] rounded-2xl rounded-br-sm bg-foreground px-4 py-2 text-background" lang="zh-HK">
                  {m.text}
                </div>
                <div className="grid size-8 shrink-0 place-items-center rounded-full bg-muted">
                  <UserIcon className="size-4" />
                </div>
              </div>
            );
          }
          if (m.role === "error") {
            return (
              <p key={m.id} className="rounded-md border border-fail/30 bg-fail/5 p-3 text-sm text-fail">
                {m.text}
              </p>
            );
          }
          if (m.role === "cart") return <CartMessage key={m.id} msg={m} />;
          return (
            <AgentMessage
              key={m.id}
              data={m.data}
              disabled={busy}
              onAdd={(p) => {
                push({ role: "user", text: `Add “${p.title}” to cart` });
                void addToCart(p, null);
              }}
            />
          );
        })}
        {busy && (
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2Icon className="size-4 animate-spin" /> Working…
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <form
        className="sticky bottom-4 flex items-end gap-2 rounded-xl border bg-background p-2 shadow-sm"
        onSubmit={(e) => {
          e.preventDefault();
          void send(input);
        }}
      >
        <Textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              void send(input);
            }
          }}
          rows={1}
          lang="zh-HK"
          placeholder="e.g. 我想要一對黑色波鞋，一百蚊以下，唔要皮   then   加 8 號入購物車"
          className="max-h-40 min-h-10 resize-none border-0 shadow-none focus-visible:ring-0"
        />
        <Button type="submit" size="icon-lg" disabled={busy || !input.trim()} aria-label="Send">
          <SendIcon />
        </Button>
      </form>
    </div>
  );
}

function AgentMessage({
  data,
  onAdd,
  disabled,
}: {
  data: AgentResponse;
  onAdd: (p: Product) => void;
  disabled: boolean;
}) {
  return (
    <div className="flex gap-2">
      <div className="grid size-8 shrink-0 place-items-center rounded-full bg-brand text-brand-foreground">
        <BotIcon className="size-4" />
      </div>
      <div className="min-w-0 flex-1 space-y-3">
        <details className="group rounded-lg border bg-muted/30 text-xs" open>
          <summary className="flex cursor-pointer items-center gap-2 px-3 py-2 text-muted-foreground">
            <WrenchIcon className="size-3.5" /> {data.steps.length} tool calls
            <span className="ml-auto tabular-nums">{data.ms} ms</span>
          </summary>
          <ol className="space-y-3 border-t px-3 py-3">
            {data.steps.map((s, i) => (
              <li key={i} className="space-y-1.5">
                <div className="flex items-center gap-2">
                  <CheckCircle2Icon className="size-3.5 text-pass" />
                  <code className="font-semibold">{s.tool}</code>
                  <span className="text-muted-foreground">{s.label}</span>
                  {s.ms != null && <span className="ml-auto tabular-nums text-muted-foreground">{Math.round(s.ms)} ms</span>}
                </div>
                <div className="pl-5 break-all text-muted-foreground">{s.detail}</div>
                {s.tool === "parse_intent" && (
                  <IntentView intent={data.intent} source={s.detail} className="pl-5" defaultOpen />
                )}
              </li>
            ))}
          </ol>
        </details>
        {data.note && (
          <p className="rounded-md border border-amber-500/30 bg-amber-400/10 px-3 py-2 text-xs text-amber-100">{data.note}</p>
        )}
        <div className="rounded-2xl rounded-tl-sm border bg-card px-4 py-3 text-sm" lang={data.language === "en" ? "en" : "zh-HK"}>
          {data.reply}
        </div>
        {data.products.length > 0 && (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {data.products.map((p, i) => (
              <ProductCard
                key={p.product_id}
                item={p}
                rank={i + 1}
                constraints={p.constraints}
                action={
                  <Button
                    size="sm"
                    variant="outline"
                    className="mt-1 w-full"
                    disabled={disabled || !p.variant_id || !p.shop_domain}
                    onClick={() => onAdd(p)}
                  >
                    <ShoppingCartIcon /> Add to cart
                  </Button>
                }
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function CartMessage({ msg }: { msg: Extract<Msg, { role: "cart" }> }) {
  const { data, product, size } = msg;
  const ok = data.status === "created";
  const demo = data.status === "demo";
  return (
    <div className="flex gap-2">
      <div className="grid size-8 shrink-0 place-items-center rounded-full bg-brand text-brand-foreground">
        <ShoppingCartIcon className="size-4" />
      </div>
      <div
        className={cn(
          "min-w-0 flex-1 space-y-2 rounded-2xl rounded-tl-sm border px-4 py-3 text-sm",
          ok && "border-pass/40",
          demo && "border-amber-400/50 bg-amber-400/10",
          data.status === "error" && "border-fail/40",
        )}
      >
        <div className="flex items-center gap-2 font-medium">
          <code className="text-xs">create_cart</code>
          <span>{data.message}</span>
        </div>
        <p className="text-muted-foreground">
          {product.title}
          {size ? ` · size ${size}` : ""} · {product.shop}
        </p>
        {data.detail && <p className="text-xs text-muted-foreground">{data.detail}</p>}
        {size && demo && (
          <p className="text-xs text-muted-foreground">
            A real run would first resolve size {size} with <code>get_product</code> to pick the matching variant.
          </p>
        )}
        {data.would_call != null && (
          <details className="text-xs">
            <summary className="cursor-pointer text-muted-foreground">Tool call arguments</summary>
            <pre className="mt-1 overflow-auto rounded-md bg-muted p-2 font-mono">
              {JSON.stringify(data.would_call, null, 2)}
            </pre>
          </details>
        )}
        <p className="flex items-center gap-1 text-xs text-muted-foreground">
          <ShieldCheckIcon className="size-3.5 text-pass" /> Stopped before checkout. No order was placed.
        </p>
      </div>
    </div>
  );
}
