// Mirrors docsplit's RunResult/SplitResult as stored in the `runs` table.
export type Item = { id: string; name: string };
export type Checklist = { items: Item[] };

export type Run = {
  id: string;
  packet_id: string;
  checklist: Checklist;
  pipeline: string;
  spec_digest: string | null;
  status: "queued" | "running" | "succeeded" | "failed";
  error: string | null;
  metadata: {
    stages: { name: string; use: string; skipped: boolean; status: string; metrics: Record<string, number> }[];
    total: { models?: string[]; tokens_in?: number; tokens_out?: number; cost_usd?: number; duration_s?: number; llm_calls?: number; pages?: number };
  } | null;
  output: {
    documents: { item_id: string; page_start: number; page_end: number }[];
    unmatched: { page_start: number; page_end: number; reason: string }[];
    violations: string[];
  } | null;
  tokens: number | null;
  cost: number | null;
  duration_ms: number | null;
  created_at: string;
};

export class ChecklistError extends Error {
  constructor(public code: "invalidJson" | "empty" | "badItem") {
    super(code);
  }
}

/** Accepts `[{id,name}]` or `{items:[...]}`; throws a ChecklistError (translated by the caller) otherwise. */
export function parseChecklist(text: string): Checklist {
  let raw: unknown;
  try {
    raw = JSON.parse(text);
  } catch {
    throw new ChecklistError("invalidJson");
  }
  const items = Array.isArray(raw) ? raw : (raw as { items?: unknown })?.items;
  if (!Array.isArray(items) || items.length === 0) throw new ChecklistError("empty");
  for (const it of items) {
    if (typeof it?.id !== "string" || typeof it?.name !== "string") throw new ChecklistError("badItem");
  }
  return { items };
}

export type Doc = { item_id: string; page_start: number; page_end: number };
/** What a person decided to keep from a run (append-only; the latest one wins). */
export type Revision = { id: string; status: "approved" | "edited"; documents: Doc[]; created_at: string };
