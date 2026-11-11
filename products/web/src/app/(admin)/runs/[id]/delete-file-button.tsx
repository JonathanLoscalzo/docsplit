"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { deleteFile } from "./actions";

export function DeleteFileButton({ packetId, filename }: { packetId: string; filename: string }) {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();

  function onClick() {
    const ok = window.confirm(
      `¿Eliminar «${filename}»?\n\nSe borra el PDF y todas las corridas hechas con él. No se puede deshacer.`,
    );
    if (!ok) return;
    setError(null);
    start(async () => {
      const res = await deleteFile(packetId);
      if (res.error) return setError(res.error);
      router.push("/runs");
    });
  }

  return (
    <div className="ml-auto flex flex-col items-end gap-1">
      <Button type="button" variant="outline" size="sm" onClick={onClick} disabled={pending}>
        <Trash2 />
        {pending ? "Eliminando…" : "Eliminar archivo"}
      </Button>
      {error && <p className="text-xs text-destructive">{error}</p>}
    </div>
  );
}
