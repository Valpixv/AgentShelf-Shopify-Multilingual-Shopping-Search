"use client";

import { CheckIcon, HelpCircleIcon, ImageOffIcon, XIcon } from "lucide-react";
import { useState } from "react";

import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { formatMoney } from "@/lib/format";
import type { ConstraintResult, RankedItem } from "@/lib/types";
import { cn } from "@/lib/utils";

const STATUS_STYLE = {
  pass: "border-pass/30 bg-pass/10 text-pass",
  fail: "border-fail/30 bg-fail/10 text-fail",
  unknown: "border-amber-400/40 bg-amber-400/10 text-amber-200",
  "n/a": "border-border bg-muted/40 text-muted-foreground",
} as const;

export function ConstraintBadge({ result }: { result: ConstraintResult }) {
  // graded results (eval/grader.py) carry a three-way status; older rows only have ok + reasons
  const status = result.status ?? (result.ok ? "pass" : "fail");
  const Icon = status === "pass" ? CheckIcon : status === "fail" ? XIcon : HelpCircleIcon;
  return (
    <Tooltip>
      <TooltipTrigger
        render={
          <span
            className={cn(
              "inline-flex h-5 shrink-0 cursor-default items-center gap-0.5 rounded-full border px-1.5 text-[11px] font-medium",
              STATUS_STYLE[status],
            )}
          />
        }
      >
        <Icon className="size-3" />
        {status}
      </TooltipTrigger>
      <TooltipContent className="max-w-72">
        {result.checks?.length ? (
          <ul className="space-y-0.5">
            {result.checks.map((c, i) => (
              <li key={i}>
                <span className={c.status === "pass" ? "text-pass" : c.status === "fail" ? "text-fail" : "text-amber-300"}>
                  {c.status === "pass" ? "✓" : c.status === "fail" ? "✗" : "?"}
                </span>{" "}
                <span className="font-medium">{c.constraint}</span>: {c.detail}
              </li>
            ))}
          </ul>
        ) : status === "n/a" ? (
          "Nothing in this request can be checked against the listing"
        ) : (
          result.reasons.join("; ") || "Meets every constraint in the intent"
        )}
      </TooltipContent>
    </Tooltip>
  );
}

const REL_COLOR = ["bg-zinc-300", "bg-amber-400", "bg-lime-500", "bg-emerald-600"];

export function ProductCard({
  item,
  rank,
  constraints,
  compact = false,
  action,
}: {
  item: RankedItem;
  rank?: number;
  constraints?: ConstraintResult;
  compact?: boolean;
  action?: React.ReactNode;
}) {
  const [broken, setBroken] = useState(false);
  const showCad = item.price_cad != null && (item.currency ?? "").toUpperCase() !== "CAD";
  const rel = typeof item.relevance === "number" ? Math.max(0, Math.min(3, Math.round(item.relevance))) : null;
  return (
    <div
      className={cn(
        "group relative flex gap-3 rounded-lg border bg-card p-2 transition-shadow hover:shadow-sm",
        !compact && "flex-col p-3",
      )}
    >
      {rel !== null && (
        <span
          title={`relevance label ${rel}/3`}
          className={cn("absolute inset-y-2 left-0 w-1 rounded-r", REL_COLOR[rel])}
        />
      )}
      <div
        className={cn(
          "relative shrink-0 overflow-hidden rounded-md bg-muted",
          compact ? "size-16" : "aspect-square w-full",
        )}
      >
        {item.image_url && !broken ? (
          <img
            src={item.image_url}
            alt=""
            loading="lazy"
            referrerPolicy="no-referrer"
            onError={() => setBroken(true)}
            className="size-full object-cover"
          />
        ) : (
          <div className="grid size-full place-items-center text-muted-foreground">
            <ImageOffIcon className="size-5" />
          </div>
        )}
        {rank !== undefined && (
          <span className="absolute top-1 left-1 rounded bg-background/90 px-1 text-[10px] font-semibold tabular-nums">
            {rank}
          </span>
        )}
      </div>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <a
          href={item.url ?? undefined}
          target="_blank"
          rel="noopener noreferrer"
          className="line-clamp-2 text-sm leading-snug font-medium hover:underline"
          title={item.title}
        >
          {item.title}
        </a>
        <div className="flex flex-wrap items-baseline gap-x-2 text-sm">
          <span className="font-semibold tabular-nums">{formatMoney(item.price, item.currency)}</span>
          {showCad && (
            <span className="text-xs text-muted-foreground tabular-nums">≈ {formatMoney(item.price_cad, "CAD")}</span>
          )}
        </div>
        <div className="mt-auto flex items-center justify-between gap-2">
          <span className="truncate text-xs text-muted-foreground" title={item.shop ?? undefined}>
            {item.shop ?? "unknown shop"}
          </span>
          {constraints && <ConstraintBadge result={constraints} />}
        </div>
        {action}
      </div>
    </div>
  );
}
