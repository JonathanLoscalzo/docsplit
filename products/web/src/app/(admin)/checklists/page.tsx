import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { createClient } from "@/lib/supabase/server";
import { deleteChecklist } from "./actions";
import { ChecklistForm } from "./checklist-form";

export default async function ChecklistsPage() {
  const supabase = await createClient();
  const { data } = await supabase.from("checklists").select("id,name,items").order("name");
  return (
    <div className="space-y-6">
      <PageHeader title="Checklists" description="Plantillas de los documentos que se esperan encontrar en un PDF." />
      <div className="rounded-lg border bg-card p-4"><ChecklistForm /></div>
      <div className="overflow-hidden rounded-lg border bg-card">
      <Table>
        <TableHeader><TableRow><TableHead>Nombre</TableHead><TableHead>Items</TableHead><TableHead /></TableRow></TableHeader>
        <TableBody>
          {(data ?? []).map((c) => (
            <TableRow key={c.id}>
              <TableCell>{c.name}</TableCell>
              <TableCell>{(c.items as { id: string; name: string }[]).map((i) => `${i.id} — ${i.name}`).join(" · ")}</TableCell>
              <TableCell className="text-right">
                <form action={deleteChecklist}><input type="hidden" name="id" value={c.id} /><Button type="submit" variant="ghost" size="sm">Borrar</Button></form>
              </TableCell>
            </TableRow>
          ))}
          {!data?.length && <TableRow><TableCell colSpan={3} className="text-center text-muted-foreground">Todavía no hay checklists. Creá uno arriba o guardá uno desde «Nueva división».</TableCell></TableRow>}
        </TableBody>
      </Table>
      </div>
    </div>
  );
}
