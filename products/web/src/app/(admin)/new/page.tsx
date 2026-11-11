import { getTranslations } from "next-intl/server";
import { createClient } from "@/lib/supabase/server";
import { PageHeader } from "@/components/page-header";
import { NewRunForm } from "./new-run-form";

export default async function NewPage() {
  const t = await getTranslations("newRun");
  const supabase = await createClient();
  const { data } = await supabase.from("checklists").select("id,name,items").order("name");
  const { data: credentials } = await supabase.from("provider_credentials").select("id,label").order("label");
  return (
    <>
      <PageHeader
        title={t("title")}
        description={t("description")}
      />
      <NewRunForm checklists={data ?? []} credentials={credentials ?? []} />
    </>
  );
}
