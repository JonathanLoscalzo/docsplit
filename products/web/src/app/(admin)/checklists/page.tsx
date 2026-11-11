import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { createClient } from "@/lib/supabase/server";
import { deleteChecklist } from "./actions";
import { ChecklistForm } from "./checklist-form";

export default async function ChecklistsPage({ searchParams }: PageProps<"/checklists">) {
  const { edit } = await searchParams;
  const t = await getTranslations();
  const supabase = await createClient();
  const { data } = await supabase.from("checklists").select("id,name,items").order("name");
  const editing = data?.find((c) => c.id === edit);
  return (
    <div className="space-y-6">
      <PageHeader title={t("checklists.title")} description={t("checklists.description")} />
      <div className="rounded-lg border bg-card p-4"><ChecklistForm key={editing?.id ?? "new"} editing={editing} /></div>
      <div className="overflow-hidden rounded-lg border bg-card">
      <Table>
        <TableHeader><TableRow><TableHead>{t("checklists.name")}</TableHead><TableHead>{t("checklists.items")}</TableHead><TableHead /></TableRow></TableHeader>
        <TableBody>
          {(data ?? []).map((c) => (
            <TableRow key={c.id}>
              <TableCell>{c.name}</TableCell>
              <TableCell>{(c.items as { id: string; name: string }[]).map((i) => `${i.id} — ${i.name}`).join(" · ")}</TableCell>
              <TableCell className="space-x-1 text-right whitespace-nowrap">
                <Button variant="ghost" size="sm" render={<Link href={`/checklists?edit=${c.id}`} />}>{t("common.edit")}</Button>
                <form className="inline" action={deleteChecklist}><input type="hidden" name="id" value={c.id} /><Button type="submit" variant="ghost" size="sm">{t("common.delete")}</Button></form>
              </TableCell>
            </TableRow>
          ))}
          {!data?.length && <TableRow><TableCell colSpan={3} className="text-center text-muted-foreground">{t("checklists.empty")}</TableCell></TableRow>}
        </TableBody>
      </Table>
      </div>
    </div>
  );
}
