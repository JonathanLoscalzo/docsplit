"use server";

import { revalidatePath } from "next/cache";
import { createClient } from "@/lib/supabase/server";
import { parseChecklist } from "@/lib/types";

export async function saveChecklist(_: string | null, form: FormData): Promise<string | null> {
  try {
    const { items } = parseChecklist(String(form.get("items")));
    const name = String(form.get("name")).trim();
    if (!name) return "Falta el nombre";
    const supabase = await createClient();
    const { error } = await supabase.from("checklists").insert({ name, items });
    if (error) return error.message;
    revalidatePath("/checklists");
    return null;
  } catch (e) {
    return e instanceof Error ? e.message : String(e);
  }
}

export async function deleteChecklist(form: FormData) {
  const supabase = await createClient();
  await supabase.from("checklists").delete().eq("id", String(form.get("id")));
  revalidatePath("/checklists");
}
