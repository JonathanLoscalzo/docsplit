export const LOCALES = ["es", "en"] as const;
export type Locale = (typeof LOCALES)[number];
export const DEFAULT_LOCALE: Locale = "es";
export const LOCALE_COOKIE = "locale";
export const isLocale = (v: unknown): v is Locale => (LOCALES as readonly unknown[]).includes(v);
