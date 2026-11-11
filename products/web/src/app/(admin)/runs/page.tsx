import Link from "next/link";
import { PageHeader } from "@/components/page-header";
import { StatusBadge } from "@/components/status-badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { createClient } from "@/lib/supabase/server";
import type { Run } from "@/lib/types";

export default async function RunsPage() {
  const supabase = await createClient();
  const { data } = await supabase
    .from("runs")
    .select("id,status,pipeline,tokens,cost,duration_ms,created_at,packets(filename),models:metadata->total->models")
    .order("created_at", { ascending: false })
    .limit(100)
    .overrideTypes<(Pick<Run, "id" | "status" | "pipeline" | "tokens" | "cost" | "duration_ms" | "created_at"> & { packets: { filename: string } | null; models: string[] | null })[]>();

  return (
    <div>
      <PageHeader title="Historial" description="Todas las corridas, de la más reciente a la más antigua." />
      <div className="overflow-hidden rounded-lg border bg-card">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Fecha</TableHead><TableHead>Archivo</TableHead><TableHead className="hidden 2xl:table-cell">Pipeline</TableHead><TableHead>Modelo</TableHead>
            <TableHead>Estado</TableHead><TableHead className="text-right">Tokens</TableHead>
            <TableHead className="text-right">Costo</TableHead><TableHead className="text-right">Duración</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {(data ?? []).map((r) => (
            <TableRow key={r.id}>
              <TableCell><Link className="underline" href={`/runs/${r.id}`}>{new Date(r.created_at).toLocaleString("es-AR")}</Link></TableCell>
              <TableCell className="max-w-72 truncate" title={r.packets?.filename}>{r.packets?.filename}</TableCell>
              <TableCell className="hidden 2xl:table-cell">{r.pipeline}</TableCell>
              <TableCell className="text-muted-foreground">{r.models?.length ? r.models.map((m) => m.replace(/^openrouter\//, "")).join(", ") : "—"}</TableCell>
              <TableCell><StatusBadge status={r.status} /></TableCell>
              <TableCell className="text-right">{r.tokens ?? "—"}</TableCell>
              <TableCell className="text-right">{r.cost != null ? `USD ${Number(r.cost).toLocaleString("es-AR", { maximumFractionDigits: Number(r.cost) < 0.01 ? 5 : 3 })}` : "—"}</TableCell>
              <TableCell className="text-right">{r.duration_ms != null ? `${(r.duration_ms / 1000).toFixed(1)}s` : "—"}</TableCell>
            </TableRow>
          ))}
          {!data?.length && <TableRow><TableCell colSpan={8} className="text-center text-muted-foreground">Todavía no hay corridas</TableCell></TableRow>}
        </TableBody>
      </Table>
      </div>
    </div>
  );
}
