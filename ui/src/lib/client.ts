import type { DataSource, Language, Query, ResultsPayload, SystemId } from "./types";

export interface QueryLite {
  id: string;
  text: string;
  language: Language;
  tags: Query["tags"];
  source?: string;
  has_results: boolean;
}

export interface QueriesResponse {
  queries: QueryLite[];
  source: DataSource;
  runSources: Record<SystemId, DataSource>;
}

export type SearchResponse = ResultsPayload & { trace?: string[] };

export function tagList(tags: Query["tags"] | undefined): string[] {
  if (!tags) return [];
  if (Array.isArray(tags)) return tags;
  return Object.entries(tags)
    .filter(([, v]) => v)
    .map(([k]) => k);
}

export const TAG_LABEL: Record<string, string> = {
  has_price: "price limit",
  has_negation: "negation",
  code_mixed: "code-mixed",
  has_occasion: "occasion",
  has_size: "size",
};

export async function getJson<T>(url: string, init?: RequestInit): Promise<T> {
  try {
    const res = await fetch(url, {
      cache: "no-store",
      ...init,
      signal: init?.signal ?? AbortSignal.timeout(90_000),
    });
    const body = (await res.json().catch(() => ({}))) as T & { error?: string };
    if (!res.ok) throw new Error(body.error || `${res.status} ${res.statusText}`);
    return body;
  } catch (error) {
    if (error instanceof Error && error.name === "TimeoutError") {
      throw new Error("Search took too long. The ranking service may still be busy. Please try again shortly.");
    }
    throw error;
  }
}

export function postJson<T>(url: string, data: unknown): Promise<T> {
  return getJson<T>(url, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(data),
  });
}
