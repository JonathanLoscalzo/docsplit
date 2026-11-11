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
    .select("id,status,pipeline,tokens,cost,duration_ms,created_at,packets(filename)")
    .order("created_at", { ascending: false })
    .limit(100)
    .overrideTypes<(Pick<Run, "id" | "status" | "pipeline" | "tokens" | "cost" | "duration_ms" | "created_at"> & { packets: { filename: string } | null })[]>();

  return (
    <div>
      <PageHeader title="Historial" description="Todas las corridas, de la más reciente a la más antigua." />
      <div className="overflow-hidden rounded-lg border bg-card">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Fecha</TableHead><TableHead>Archivo</TableHead><TableHead>Pipeline</TableHead>
            <TableHead>Estado</TableHead><TableHead className="text-right">Tokens</TableHead>
            <TableHead className="text-right">Costo</TableHead><TableHead className="text-right">Duración</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {(data ?? []).map((r) => (
            <TableRow key={r.id}>
              <TableCell><Link className="underline" href={`/runs/${r.id}`}>{new Date(r.created_at).toLocaleString("es-AR")}</Link></TableCell>
              <TableCell>{r.packets?.filename}</TableCell>
              <TableCell>{r.pipeline}</TableCell>
              <TableCell><StatusBadge status={r.status} /></TableCell>
              <TableCell className="text-right">{r.tokens ?? "—"}</TableCell>
              <TableCell className="text-right">{r.cost != null ? `$${Number(r.cost).toFixed(4)}` : "—"}</TableCell>
              <TableCell className="text-right">{r.duration_ms != null ? `${(r.duration_ms / 1000).toFixed(1)}s` : "—"}</TableCell>
            </TableRow>
          ))}
          {!data?.length && <TableRow><TableCell colSpan={7} className="text-center text-muted-foreground">Todavía no hay corridas</TableCell></TableRow>}
        </TableBody>
      </Table>
      </div>
    </div>
  );
}
