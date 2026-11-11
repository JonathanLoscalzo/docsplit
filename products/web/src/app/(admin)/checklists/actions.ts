"use server";

import { getTranslations } from "next-intl/server";
import { revalidatePath } from "next/cache";
import { describeError } from "@/lib/errors";
import { createClient } from "@/lib/supabase/server";
import { parseChecklist } from "@/lib/types";

export async function saveChecklist(_: string | null, form: FormData): Promise<string | null> {
  const t = await getTranslations("errors");
  try {
    const { items } = parseChecklist(String(form.get("items")));
    const name = String(form.get("name")).trim();
    if (!name) return t("nameMissing");
    const supabase = await createClient();
    const id = String(form.get("id") ?? "");
    // Editing in place is safe: every run keeps its own snapshot of the checklist it used.
    const { error } = id
      ? await supabase.from("checklists").update({ name, items }).eq("id", id)
      : await supabase.from("checklists").insert({ name, items });
    if (error) return error.message;
    revalidatePath("/checklists");
    return null;
  } catch (e) {
    return describeError(t, e);
  }
}

export async function deleteChecklist(form: FormData) {
  const supabase = await createClient();
  await supabase.from("checklists").delete().eq("id", String(form.get("id")));
  revalidatePath("/checklists");
}
