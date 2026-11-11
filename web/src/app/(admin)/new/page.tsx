import { createClient } from "@/lib/supabase/server";
import { NewRunForm } from "./new-run-form";

export default async function NewPage() {
  const supabase = await createClient();
  const { data } = await supabase.from("checklists").select("id,name,items").order("name");
  const { data: credentials } = await supabase.from("provider_credentials").select("id,label").order("label");
  return <NewRunForm checklists={data ?? []} credentials={credentials ?? []} />;
}
