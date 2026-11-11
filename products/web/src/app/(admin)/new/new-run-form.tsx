"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Upload } from "lucide-react";
import { Textarea } from "@/components/ui/textarea";
import { createClient } from "@/lib/supabase/client";
import { startRun } from "./actions";

type Saved = { id: string; name: string; items: unknown };

export function NewRunForm({ checklists, credentials }: { checklists: Saved[]; credentials: { id: string; label: string }[] }) {
  const router = useRouter();
  const [file, setFile] = useState<File | null>(null);
  const [text, setText] = useState('[\n  {"id": "FORM_A", "name": "Formulario A"}\n]');
  const [savedId, setSavedId] = useState(""); // library checklist in use ("" = the one typed below)
  const [saveAs, setSaveAs] = useState("");
  const [credential, setCredential] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();

  function submit() {
    if (!file) return setError("Elegí un PDF");
    setError(null);
    start(async () => {
      const supabase = createClient();
      const { data: { user } } = await supabase.auth.getUser();
      const path = `${user!.id}/${crypto.randomUUID()}.pdf`;
      const up = await supabase.storage.from("packets").upload(path, file, { contentType: "application/pdf" });
      if (up.error) return setError(up.error.message);
      const { data: packet, error: e } = await supabase
        .from("packets")
        .insert({ storage_path: path, filename: file.name, size_bytes: file.size })
        .select("id")
        .single();
      if (e) return setError(e.message);
      const res = await startRun({
        packetId: packet.id,
        checklistId: savedId || undefined,
        checklistText: savedId ? undefined : text,
        saveAs: savedId ? undefined : saveAs,
        credentialId: credential,
      });
      if (res.error) return setError(res.error);
      router.push(`/runs/${res.runId}`);
    });
  }

  return (
    <Card className="max-w-2xl">
      <CardContent className="space-y-4">
        <div className="space-y-2">
          <Label>PDF</Label>
          <label className="flex cursor-pointer flex-col items-center gap-1 rounded-lg border-2 border-dashed p-8 text-center transition-colors hover:bg-accent/50">
            <Upload className="size-5 text-muted-foreground" />
            <span className="text-sm font-medium">{file ? file.name : "Elegí un PDF"}</span>
            <span className="text-xs text-muted-foreground">
              {file ? `${(file.size / 1048576).toFixed(1)} MB` : "Hasta 100 MB"}
            </span>
            <input type="file" accept="application/pdf" className="sr-only" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </label>
        </div>
        <Label>Checklist</Label>
        {checklists.length > 0 && (
          <select
            className="h-9 w-full rounded-md border bg-background px-2 text-sm"
            value={savedId}
            onChange={(e) => {
              const c = checklists.find((x) => x.id === e.target.value);
              setSavedId(e.target.value);
              if (c) setText(JSON.stringify(c.items, null, 2));
            }}
          >
            <option value="">Escribir uno nuevo…</option>
            {checklists.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        )}
        <Textarea
          rows={8}
          className="font-mono text-xs"
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            setSavedId(""); // edited: it is no longer the saved one, it goes inline
          }}
        />
        {savedId ? (
          <p className="text-xs text-muted-foreground">Se usa el checklist guardado tal cual está en la biblioteca.</p>
        ) : (
          <Input value={saveAs} onChange={(e) => setSaveAs(e.target.value)} placeholder="Guardar en la biblioteca como… (opcional)" />
        )}
        <Label>Modelo y credencial</Label>
        <select className="h-9 w-full rounded-md border bg-background px-2 text-sm" value={credential} onChange={(e) => setCredential(e.target.value)}>
          <option value="">Credencial: la del servidor</option>
          {credentials.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
        </select>
        {error && <p className="text-sm text-destructive">{error}</p>}
        <Button onClick={submit} disabled={pending}>{pending ? "Subiendo…" : "Ejecutar"}</Button>
      </CardContent>
    </Card>
  );
}
