"use client";

import { useFormatter, useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { StatusBadge } from "@/components/status-badge";
import { DeleteFileButton } from "./delete-file-button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { createClient } from "@/lib/supabase/client";
import type { Revision, Run } from "@/lib/types";
import { Review } from "./review";

export function RunView({ initial, filename, pdfUrl, initialRevision }: { initial: Run; filename: string; pdfUrl: string | null; initialRevision: Revision | null }) {
  const t = useTranslations("run");
  const [run, setRun] = useState(initial);
  const [page, setPage] = useState(1);
  const [revision, setRevision] = useState(initialRevision);
  const [editing, setEditing] = useState(false);

  useEffect(() => {
    const supabase = createClient();
    const ch = supabase
      .channel(`run-${initial.id}`)
      .on("postgres_changes", { event: "UPDATE", schema: "public", table: "runs", filter: `id=eq.${initial.id}` },
        (p) => setRun((r) => ({ ...r, ...(p.new as Run) })))
      .subscribe();
    return () => { supabase.removeChannel(ch); };
  }, [initial.id]);

  const names = Object.fromEntries(run.checklist.items.map((i) => [i.id, i.name]));
  const out = run.output;
  const docs = revision?.documents ?? out?.documents ?? []; // the saved revision wins over what the engine produced

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <div className="min-w-0 space-y-4">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-semibold tracking-tight">{filename}</h1>
          <StatusBadge status={run.status} />
          <DeleteFileButton packetId={run.packet_id} filename={filename} />
        </div>
        {run.error && <p className="text-sm text-destructive">{run.error}</p>}
        <RunSummary run={run} />
        <ChecklistUsed run={run} />
        {(run.status === "queued" || run.status === "running") && <p className="text-sm text-muted-foreground">{t("processing")}</p>}

        {out && (
          <Card>
            <CardHeader><CardTitle>{t("documents")}</CardTitle></CardHeader>
            <CardContent className="space-y-4">
              <Review runId={run.id} items={run.checklist.items} docs={docs} revision={revision} onSaved={setRevision} onEditing={setEditing} />
              {!editing && <Table>
                <TableHeader><TableRow><TableHead>{t("document")}</TableHead><TableHead className="w-24 text-right">{t("pages")}</TableHead></TableRow></TableHeader>
                <TableBody>
                  {docs.map((d, i) => (
                    <TableRow key={i} className="cursor-pointer" onClick={() => setPage(d.page_start)}>
                      <TableCell className="whitespace-normal">{names[d.item_id] ?? d.item_id}</TableCell>
                      <TableCell className="text-right tabular-nums">{d.page_start}–{d.page_end}</TableCell>
                    </TableRow>
                  ))}
                  {out.unmatched.map((u, i) => (
                    <TableRow key={`u${i}`} className="text-muted-foreground" onClick={() => setPage(u.page_start)}>
                      <TableCell className="whitespace-normal">{t("unclassified", { reason: u.reason })}</TableCell>
                      <TableCell className="text-right tabular-nums">{u.page_start}–{u.page_end}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>}
              {out.violations.length > 0 && (
                <ul className="mt-3 list-disc pl-5 text-sm text-destructive">
                  {out.violations.map((v, i) => <li key={i}>{v}</li>)}
                </ul>
              )}
            </CardContent>
          </Card>
        )}

        {run.metadata && (
          <Card>
            <CardHeader><CardTitle>{t("stages", { pipeline: run.pipeline })}</CardTitle></CardHeader>
            <CardContent>
              <Table>
                <TableHeader>
                  <TableRow><TableHead>{t("stage")}</TableHead><TableHead>{t("state")}</TableHead>
                    <TableHead className="text-right">{t("stageTokens")}</TableHead><TableHead className="text-right">{t("seconds")}</TableHead></TableRow>
                </TableHeader>
                <TableBody>
                  {run.metadata.stages.map((s, i) => (
                    <TableRow key={i}>
                      <TableCell>{s.name}: {s.use}</TableCell>
                      <TableCell>{s.skipped ? t("skipped") : s.status}</TableCell>
                      <TableCell className="text-right">{(s.metrics.tokens_in ?? 0) + (s.metrics.tokens_out ?? 0)}</TableCell>
                      <TableCell className="text-right">{(s.metrics.duration_s ?? 0).toFixed(1)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        )}
      </div>

      {pdfUrl && (
        // the browser's own PDF viewer jumps to a page with #page=N
        <iframe key={page} src={`${pdfUrl}#page=${page}`} className="h-[80vh] w-full rounded-md border" title={t("pdfTitle")} />
      )}
    </div>
  );
}

function RunSummary({ run }: { run: Run }) {
  const t = useTranslations("run");
  const format = useFormatter();
  const total = run.metadata?.total;
  const stat = (label: string, value: React.ReactNode) => (
    <div key={label} className="space-y-0.5">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-sm font-medium">{value}</dd>
    </div>
  );
  const models = total?.models?.length ? total.models.map((m) => m.replace(/^openrouter\//, "")).join(", ") : "—";
  return (
    <Card>
      <CardContent>
        <dl className="grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-3">
          {stat(t("pipeline"), <>{run.pipeline}{run.spec_digest && <span className="ml-1 font-mono text-xs text-muted-foreground">{run.spec_digest.slice(0, 7)}</span>}</>)}
          {stat(t("model"), models)}
          {stat(t("date"), format.dateTime(new Date(run.created_at), { dateStyle: "short", timeStyle: "medium" }))}
          {stat(t("tokens"), total ? t("tokensValue", { input: format.number(total.tokens_in ?? 0), output: format.number(total.tokens_out ?? 0) }) : "—")}
          {stat(t("cost"), run.cost != null ? `USD ${format.number(Number(run.cost), { maximumFractionDigits: Number(run.cost) < 0.01 ? 5 : 3 })}` : "—")}
          {stat(t("duration"), run.duration_ms != null ? `${(run.duration_ms / 1000).toFixed(1)} s` : "—")}
        </dl>
      </CardContent>
    </Card>
  );
}

function ChecklistUsed({ run }: { run: Run }) {
  const t = useTranslations("run");
  return (
    <Card>
      <CardHeader><CardTitle>{t("checklistUsed")}</CardTitle></CardHeader>
      <CardContent>
        <ul className="space-y-1 text-sm">
          {run.checklist.items.map((i) => (
            <li key={i.id} className="flex gap-2">
              <span className="w-28 shrink-0 font-mono text-xs text-muted-foreground">{i.id}</span>
              <span>{i.name}</span>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
