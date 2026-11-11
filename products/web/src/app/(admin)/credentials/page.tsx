import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { createClient } from "@/lib/supabase/server";
import { deleteCredential } from "./actions";
import { CredentialForm } from "./credential-form";

export default async function CredentialsPage() {
  const supabase = await createClient();
  const { data } = await supabase.from("provider_credentials").select("id,provider,label,config").order("created_at");
  const { data: setting } = await supabase.from("settings").select("value").eq("key", "default_pipeline").maybeSingle();
  return (
    <div className="space-y-6">
      <PageHeader
        title="Credenciales"
        description="Tus propias keys para los modelos. Se guardan cifradas y no se pueden volver a leer desde el navegador."
      />
      <p className="text-sm text-muted-foreground">
        Pipeline por defecto: <span className="font-mono text-foreground">{String(setting?.value ?? "—")}</span>
        <span className="ml-1">(configuración del servidor, solo lectura)</span>
      </p>
      <div className="rounded-lg border bg-card p-4"><CredentialForm /></div>
      <div className="overflow-hidden rounded-lg border bg-card">
      <Table>
        <TableHeader><TableRow><TableHead>Nombre</TableHead><TableHead>Proveedor</TableHead><TableHead>Modelo</TableHead><TableHead /></TableRow></TableHeader>
        <TableBody>
          {(data ?? []).map((c) => (
            <TableRow key={c.id}>
              <TableCell>{c.label}</TableCell>
              <TableCell>{c.provider}</TableCell>
              <TableCell>{(c.config as { model?: string }).model}</TableCell>
              <TableCell className="text-right">
                <form action={deleteCredential}><input type="hidden" name="id" value={c.id} /><Button type="submit" variant="ghost" size="sm">Borrar</Button></form>
              </TableCell>
            </TableRow>
          ))}
          {!data?.length && <TableRow><TableCell colSpan={4} className="text-center text-muted-foreground">Todavía no cargaste ninguna credencial. Sin una, se usa la del servidor.</TableCell></TableRow>}
        </TableBody>
      </Table>
      </div>
    </div>
  );
}
