"use client";

import { Button } from "@/components/ui/button";

// Catches errors thrown while rendering an admin page (e.g. the database is unreachable).
export default function AdminError({ reset }: { error: Error; reset: () => void }) {
  return (
    <div className="mx-auto max-w-md space-y-3 py-16 text-center">
      <h1 className="text-xl font-semibold">Algo salió mal</h1>
      <p className="text-sm text-muted-foreground">No se pudo cargar esta pantalla. Revisá que la base de datos esté disponible y probá de nuevo.</p>
      <Button type="button" onClick={reset}>Reintentar</Button>
    </div>
  );
}
