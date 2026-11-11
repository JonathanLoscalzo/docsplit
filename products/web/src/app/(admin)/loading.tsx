import { useTranslations } from "next-intl";
import { Skeleton } from "@/components/ui/skeleton";

// Shown by Next while any admin page is fetching its data.
export default function Loading() {
  const t = useTranslations("loading");
  return (
    <div className="space-y-6" aria-busy="true" aria-label={t("label")}>
      <div className="space-y-2">
        <Skeleton className="h-8 w-56" />
        <Skeleton className="h-4 w-96 max-w-full" />
      </div>
      <Skeleton className="h-64 w-full" />
    </div>
  );
}
