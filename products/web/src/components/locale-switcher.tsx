"use client";

import { useLocale, useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useTransition } from "react";
import { setLocale } from "@/i18n/actions";
import { LOCALES } from "@/i18n/locales";

export function LocaleSwitcher() {
  const t = useTranslations("locale");
  const locale = useLocale();
  const router = useRouter();
  const [pending, start] = useTransition();

  return (
    <select
      aria-label={t("label")}
      value={locale}
      disabled={pending}
      onChange={(e) => start(async () => { await setLocale(e.target.value); router.refresh(); })}
      className="h-8 rounded-md border bg-background px-2 text-xs uppercase"
    >
      {LOCALES.map((l) => <option key={l} value={l}>{l}</option>)}
    </select>
  );
}
