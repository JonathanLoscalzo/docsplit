import { createClient } from "@/lib/supabase/server";
import { PageHeader } from "@/components/page-header";
import { NewRunForm } from "./new-run-form";

export default async function NewPage() {
  const supabase = await createClient();
  const { data } = await supabase.from("checklists").select("id,name,items").order("name");
  const { data: credentials } = await supabase.from("provider_credentials").select("id,label").order("label");
  return (
    <>
      <PageHeader
        title="Nueva división"
        description="Subí un PDF con varios documentos y un checklist. Se detecta dónde empieza y termina cada uno."
      />
      <NewRunForm checklists={data ?? []} credentials={credentials ?? []} />
    </>
  );
}
