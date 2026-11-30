"use client";

import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { constraintChips } from "@/lib/constraints";
import type { Intent } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Compact intent summary (chips) with an expandable JSON view. */
export function IntentView({
  intent,
  source,
  gold,
  defaultOpen = false,
  className,
}: {
  intent: Intent | null;
  source?: string;
  gold?: Intent | null;
  defaultOpen?: boolean;
  className?: string;
}) {
  const [open, setOpen] = useState(defaultOpen);
  const [showGold, setShowGold] = useState(false);
  if (!intent) {
    return <p className={cn("text-sm text-muted-foreground", className)}>No parsed intent available.</p>;
  }
  const shown = showGold && gold ? gold : intent;
  const extras: string[] = [];
  if (intent.category) extras.push(intent.category);
  if (intent.audience) extras.push(intent.audience);
  if (intent.occasion) extras.push(`for ${intent.occasion}`);
  for (const m of intent.must_have ?? []) extras.push(`+ ${m}`);
  if (intent.attributes?.style) extras.push(intent.attributes.style);
  return (
    <div className={cn("space-y-2", className)}>
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="mr-1 text-xs font-medium tracking-wide text-muted-foreground uppercase">Intent</span>
        {extras.map((c) => (
          <Badge key={c} variant="secondary" className="font-normal">
            {c}
          </Badge>
        ))}
        {constraintChips(intent).map((c) => (
          <Badge key={c} variant="outline" className="border-brand/40 font-normal text-brand">
            {c}
          </Badge>
        ))}
        <Badge variant="outline" className="font-normal text-muted-foreground">
          lang: {intent.language}
        </Badge>
        <Button variant="ghost" size="xs" className="ml-auto" onClick={() => setOpen((o) => !o)}>
          {open ? "Hide JSON" : "Show JSON"}
        </Button>
      </div>
      {open && (
        <div className="rounded-md border bg-muted/40">
          <div className="flex items-center gap-2 border-b px-3 py-1.5 text-xs text-muted-foreground">
            <span>{showGold ? "gold label (hand-written)" : `parsed by: ${source ?? "intent layer"}`}</span>
            {gold && (
              <Button variant="link" size="xs" className="ml-auto h-auto p-0" onClick={() => setShowGold((g) => !g)}>
                {showGold ? "show parsed" : "compare with gold"}
              </Button>
            )}
          </div>
          <pre className="max-h-72 overflow-auto p-3 font-mono text-xs leading-relaxed">
            {JSON.stringify(shown, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
}
