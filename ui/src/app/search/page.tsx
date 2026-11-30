import type { Metadata } from "next";
import { Suspense } from "react";

import { SearchClient } from "./search-client";

export const metadata: Metadata = { title: "Search" };

export default function SearchPage() {
  return (
    <Suspense fallback={<div className="p-8 text-sm text-muted-foreground">Loading…</div>}>
      <SearchClient />
    </Suspense>
  );
}
