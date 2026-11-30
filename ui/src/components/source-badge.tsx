import { Badge } from "@/components/ui/badge";
import type { DataSource } from "@/lib/types";
import { cn } from "@/lib/utils";

const STYLE: Record<DataSource, { label: string; cls: string; title: string }> = {
  real: { label: "pipeline data", cls: "border-pass/40 text-pass", title: "Read from data/ or eval/results/" },
  live: { label: "live", cls: "border-brand/40 text-brand", title: "Computed just now by the Python pipeline" },
  fixture: {
    label: "fixture",
    cls: "border-amber-400/50 text-amber-300",
    title: "ui/fixtures/: real Shop MCP results for a query subset, used until the pipeline writes data/runs",
  },
  missing: { label: "no data", cls: "text-muted-foreground", title: "No file found" },
};

export function SourceBadge({ source, className }: { source: DataSource | undefined; className?: string }) {
  const s = STYLE[source ?? "missing"];
  return (
    <Badge variant="outline" title={s.title} className={cn("font-normal", s.cls, className)}>
      {s.label}
    </Badge>
  );
}
