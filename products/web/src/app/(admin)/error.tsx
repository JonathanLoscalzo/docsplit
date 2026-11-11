"use client";

import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";

// Catches errors thrown while rendering an admin page (e.g. the database is unreachable).
export default function AdminError({ reset }: { error: Error; reset: () => void }) {
  const t = useTranslations();
  return (
    <div className="mx-auto max-w-md space-y-3 py-16 text-center">
      <h1 className="text-xl font-semibold">{t("error.title")}</h1>
      <p className="text-sm text-muted-foreground">{t("error.body")}</p>
      <Button type="button" onClick={reset}>{t("common.retry")}</Button>
    </div>
  );
}
