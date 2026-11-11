import { ChecklistError } from "./types";

/** Turns anything thrown into a user-facing message; `t` is the "errors" namespace of the current language. */
export function describeError(t: (key: string) => string, e: unknown): string {
  if (e instanceof ChecklistError) return t(`checklist.${e.code}`);
  return e instanceof Error ? e.message : String(e);
}
