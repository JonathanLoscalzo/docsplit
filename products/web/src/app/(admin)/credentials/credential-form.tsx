"use client";

import { useTranslations } from "next-intl";
import { useActionState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { saveCredential } from "./actions";

export function CredentialForm() {
  const t = useTranslations("credentials");
  const [error, action, pending] = useActionState(saveCredential, null);
  return (
    <form action={action} className="grid max-w-xl gap-2">
      <select name="provider" className="h-9 rounded-md border bg-background px-2 text-sm">
        {["openrouter", "gemini", "anthropic", "xai", "bedrock", "openai"].map((p) => <option key={p}>{p}</option>)}
      </select>
      <Input name="label" placeholder={t("labelPlaceholder")} />
      <Input name="model" placeholder={t("modelPlaceholder")} required />
      <Input name="api_key" type="password" placeholder={t("apiKey")} autoComplete="off" />
      <details className="text-sm">
        <summary className="cursor-pointer text-muted-foreground">{t("advanced")}</summary>
        <div className="mt-2 grid gap-2">
          <Input name="aws_access_key_id" placeholder={t("awsKeyId")} autoComplete="off" />
          <Input name="aws_secret_access_key" type="password" placeholder={t("awsSecret")} autoComplete="off" />
          <Input name="aws_region_name" placeholder={t("awsRegion")} />
          <Input name="api_base" placeholder={t("apiBase")} />
        </div>
      </details>
      {error && <p className="text-sm text-destructive">{error}</p>}
      <Button type="submit" disabled={pending}>{t("save")}</Button>
    </form>
  );
}
