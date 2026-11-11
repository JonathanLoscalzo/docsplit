import { Badge } from "@/components/ui/badge";
import type { Run } from "@/lib/types";

const STYLE: Record<Run["status"], "default" | "secondary" | "destructive" | "outline"> = {
  queued: "outline",
  running: "secondary",
  succeeded: "default",
  failed: "destructive",
};

export const StatusBadge = ({ status }: { status: Run["status"] }) => <Badge variant={STYLE[status]}>{status}</Badge>;
