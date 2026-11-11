import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { createClient } from "@/lib/supabase/server";
import { deleteCredential } from "./actions";
import { CredentialForm } from "./credential-form";

export default async function CredentialsPage() {
  const supabase = await createClient();
  const { data } = await supabase.from("provider_credentials").select("id,provider,label,config").order("created_at");
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold">Credenciales</h1>
        <p className="text-sm text-muted-foreground">
          Tus propias keys para los modelos. Se guardan cifradas y no se pueden volver a leer desde el navegador.
        </p>
      </div>
      <CredentialForm />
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
        </TableBody>
      </Table>
    </div>
  );
}
