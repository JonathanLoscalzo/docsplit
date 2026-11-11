import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { Run } from "@/lib/types";

const STYLE: Record<Run["status"], { label: string; cls: string; dot: string }> = {
  queued: { label: "En cola", cls: "text-muted-foreground", dot: "bg-muted-foreground/60" },
  running: { label: "Procesando", cls: "text-blue-700 dark:text-blue-300", dot: "bg-blue-500 animate-pulse" },
  succeeded: { label: "Completada", cls: "text-emerald-700 dark:text-emerald-300", dot: "bg-emerald-500" },
  failed: { label: "Falló", cls: "text-red-700 dark:text-red-300", dot: "bg-red-500" },
};

export function StatusBadge({ status }: { status: Run["status"] }) {
  const s = STYLE[status];
  return (
    <Badge variant="outline" className={cn("gap-1.5 font-medium", s.cls)}>
      <span className={cn("size-1.5 rounded-full", s.dot)} />
      {s.label}
    </Badge>
  );
}
