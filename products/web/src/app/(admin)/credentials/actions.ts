"use server";

import { getTranslations } from "next-intl/server";
import { revalidatePath } from "next/cache";
import { describeError } from "@/lib/errors";
import { encryptSecret } from "@/lib/crypto";
import { createClient } from "@/lib/supabase/server";
import { adminClient } from "@/lib/supabase/admin";

const SECRET_FIELDS = ["api_key", "aws_access_key_id", "aws_secret_access_key"];
const CONFIG_FIELDS = ["model", "api_base", "aws_region_name"];

async function requireAdmin() {
  const t = await getTranslations("errors");
  const supabase = await createClient();
  const { data: { user } } = await supabase.auth.getUser();
  const { data: admin } = await supabase.from("admins").select("email").maybeSingle();
  if (!user || !admin) throw new Error(t("notAuthorized"));
  return user;
}

export async function saveCredential(_: string | null, form: FormData): Promise<string | null> {
  const t = await getTranslations("errors");
  try {
    const user = await requireAdmin();
    const pick = (names: string[]) =>
      Object.fromEntries(names.map((n) => [n, String(form.get(n) ?? "").trim()]).filter(([, v]) => v));
    const secret = pick(SECRET_FIELDS);
    const config = pick(CONFIG_FIELDS);
    if (!config.model) return t("modelMissing");
    if (!Object.keys(secret).length) return t("keyMissing");
    const { error } = await adminClient().from("provider_credentials").insert({
      owner: user.id,
      provider: String(form.get("provider")),
      label: String(form.get("label")).trim() || String(form.get("provider")),
      secret_enc: encryptSecret(secret),
      config,
    });
    if (error) return error.message;
    revalidatePath("/credentials");
    return null;
  } catch (e) {
    return describeError(t, e);
  }
}

export async function deleteCredential(form: FormData) {
  await requireAdmin();
  await adminClient().from("provider_credentials").delete().eq("id", String(form.get("id")));
  revalidatePath("/credentials");
}
