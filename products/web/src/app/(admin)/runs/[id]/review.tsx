"use client";

import { useFormatter, useTranslations } from "next-intl";
import { useState, useTransition } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { createClient } from "@/lib/supabase/client";
import type { Doc, Item, Revision } from "@/lib/types";

/** Review of a run's documents: save them as they are, or edit the page ranges and save that. Each save is a new revision. */
export function Review({ runId, items, docs, revision, onSaved, onEditing }: {
  runId: string; items: Item[]; docs: Doc[]; revision: Revision | null;
  onSaved: (r: Revision) => void; onEditing: (editing: boolean) => void;
}) {
  const t = useTranslations("run");
  const format = useFormatter();
  const [rows, setRows] = useState<Doc[] | null>(null); // null = not editing
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const names = Object.fromEntries(items.map((i) => [i.id, i.name]));

  function save(status: Revision["status"], documents: Doc[]) {
    const bad = documents.find((d) => !(d.page_start >= 1 && d.page_start <= d.page_end));
    if (bad) return setError(t("rangeInvalid", { name: names[bad.item_id] ?? bad.item_id }));
    setError(null);
    start(async () => {
      const { data, error } = await createClient()
        .from("run_revisions").insert({ run_id: runId, status, documents }).select("id,status,documents,created_at").single();
      if (error) return setError(error.message);
      onSaved(data as Revision);
      setRows(null);
      onEditing(false);
    });
  }

  const set = (i: number, patch: Partial<Doc>) => setRows((r) => r!.map((d, j) => (j === i ? { ...d, ...patch } : d)));

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant="outline">{revision ? t(`revision.${revision.status}`) : t("revision.none")}</Badge>
        {revision && <span className="text-xs text-muted-foreground">{t("savedAt", { date: format.dateTime(new Date(revision.created_at), { dateStyle: "short", timeStyle: "short" }) })}</span>}
        {!rows && (
          <div className="ml-auto flex gap-2">
            <Button variant="outline" size="sm" onClick={() => { setRows(docs.map((d) => ({ ...d }))); onEditing(true); }}>{t("edit")}</Button>
            <Button size="sm" disabled={pending} onClick={() => save("approved", docs)}>{pending ? t("saving") : t("saveAsIs")}</Button>
          </div>
        )}
      </div>
      {rows && (
        <div className="space-y-2">
          {rows.map((d, i) => (
            <div key={i} className="flex flex-wrap items-center gap-2">
              <select className="h-9 min-w-0 flex-1 rounded-md border bg-background px-2 text-sm" value={d.item_id} onChange={(e) => set(i, { item_id: e.target.value })}>
                {items.map((it) => <option key={it.id} value={it.id}>{it.name}</option>)}
              </select>
              <Input type="number" min={1} className="w-20" aria-label={t("from")} value={d.page_start} onChange={(e) => set(i, { page_start: Number(e.target.value) })} />
              <span>–</span>
              <Input type="number" min={1} className="w-20" aria-label={t("to")} value={d.page_end} onChange={(e) => set(i, { page_end: Number(e.target.value) })} />
              <Button variant="ghost" size="sm" onClick={() => setRows((r) => r!.filter((_, j) => j !== i))}>{t("remove")}</Button>
            </div>
          ))}
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" size="sm" onClick={() => setRows((r) => [...r!, { item_id: items[0].id, page_start: 1, page_end: 1 }])}>{t("addDoc")}</Button>
            <Button size="sm" disabled={pending} onClick={() => save("edited", rows)}>{pending ? t("saving") : t("saveChanges")}</Button>
            <Button variant="ghost" size="sm" onClick={() => { setRows(null); setError(null); onEditing(false); }}>{t("cancel")}</Button>
          </div>
        </div>
      )}
      {error && <p className="text-sm text-destructive">{error}</p>}
    </div>
  );
}
