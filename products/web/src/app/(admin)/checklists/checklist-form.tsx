"use client";

import { useTranslations } from "next-intl";
import { useActionState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import Link from "next/link";
import { saveChecklist } from "./actions";

type Editing = { id: string; name: string; items: unknown };

export function ChecklistForm({ editing }: { editing?: Editing }) {
  const t = useTranslations("checklists");
  const [error, action, pending] = useActionState(saveChecklist, null);
  return (
    <form action={action} className="max-w-xl space-y-2">
      {editing && <input type="hidden" name="id" value={editing.id} />}
      <Input name="name" placeholder={t("namePlaceholder")} defaultValue={editing?.name} required />
      <Textarea name="items" rows={6} className="font-mono text-xs" defaultValue={editing ? JSON.stringify(editing.items, null, 2) : '[{"id": "FORM_A", "name": "Formulario A"}]'} />
      <p className="text-xs text-muted-foreground">{t("itemsHint")}</p>
      {error && <p className="text-sm text-destructive">{error}</p>}
      <div className="flex gap-2">
        <Button type="submit" disabled={pending}>{editing ? t("saveChanges") : t("save")}</Button>
        {editing && <Button variant="ghost" render={<Link href="/checklists" />}>{t("cancel")}</Button>}
      </div>
    </form>
  );
}
