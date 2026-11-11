import { getFormatter, getTranslations } from "next-intl/server";
import Link from "next/link";
import { PageHeader } from "@/components/page-header";
import { StatusBadge } from "@/components/status-badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { createClient } from "@/lib/supabase/server";
import type { Run } from "@/lib/types";

export default async function RunsPage() {
  const t = await getTranslations("runs");
  const format = await getFormatter();
  const money = (n: number) => `USD ${format.number(n, { maximumFractionDigits: n < 0.01 ? 5 : 3 })}`;
  const supabase = await createClient();
  const { data } = await supabase
    .from("runs")
    .select("id,status,pipeline,tokens,cost,duration_ms,created_at,packets(filename),models:metadata->total->models")
    .order("created_at", { ascending: false })
    .limit(100)
    .overrideTypes<(Pick<Run, "id" | "status" | "pipeline" | "tokens" | "cost" | "duration_ms" | "created_at"> & { packets: { filename: string } | null; models: string[] | null })[]>();

  return (
    <div>
      <PageHeader title={t("title")} description={t("description")} />
      <div className="overflow-hidden rounded-lg border bg-card">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>{t("date")}</TableHead><TableHead>{t("file")}</TableHead><TableHead className="hidden 2xl:table-cell">{t("pipeline")}</TableHead><TableHead>{t("model")}</TableHead>
            <TableHead>{t("status")}</TableHead><TableHead className="text-right">{t("tokens")}</TableHead>
            <TableHead className="text-right">{t("cost")}</TableHead><TableHead className="text-right">{t("duration")}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {(data ?? []).map((r) => (
            <TableRow key={r.id}>
              <TableCell><Link className="underline" href={`/runs/${r.id}`}>{format.dateTime(new Date(r.created_at), { dateStyle: "short", timeStyle: "medium" })}</Link></TableCell>
              <TableCell className="max-w-72 truncate" title={r.packets?.filename}>{r.packets?.filename}</TableCell>
              <TableCell className="hidden 2xl:table-cell">{r.pipeline}</TableCell>
              <TableCell className="text-muted-foreground">{r.models?.length ? r.models.map((m) => m.replace(/^openrouter\//, "")).join(", ") : "—"}</TableCell>
              <TableCell><StatusBadge status={r.status} /></TableCell>
              <TableCell className="text-right">{r.tokens ?? "—"}</TableCell>
              <TableCell className="text-right">{r.cost != null ? money(Number(r.cost)) : "—"}</TableCell>
              <TableCell className="text-right">{r.duration_ms != null ? `${(r.duration_ms / 1000).toFixed(1)}s` : "—"}</TableCell>
            </TableRow>
          ))}
          {!data?.length && <TableRow><TableCell colSpan={8} className="text-center text-muted-foreground">{t("empty")}</TableCell></TableRow>}
        </TableBody>
      </Table>
      </div>
    </div>
  );
}
