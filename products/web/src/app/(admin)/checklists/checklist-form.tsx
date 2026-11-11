"use client";

import { useTranslations } from "next-intl";
import { useActionState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { saveChecklist } from "./actions";

export function ChecklistForm() {
  const t = useTranslations("checklists");
  const [error, action, pending] = useActionState(saveChecklist, null);
  return (
    <form action={action} className="max-w-xl space-y-2">
      <Input name="name" placeholder={t("namePlaceholder")} required />
      <Textarea name="items" rows={6} className="font-mono text-xs" defaultValue={'[{"id": "FORM_A", "name": "Formulario A"}]'} />
      {error && <p className="text-sm text-destructive">{error}</p>}
      <Button type="submit" disabled={pending}>{t("save")}</Button>
    </form>
  );
}
