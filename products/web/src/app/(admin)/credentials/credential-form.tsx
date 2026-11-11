"use client";

import { useActionState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { saveCredential } from "./actions";

export function CredentialForm() {
  const [error, action, pending] = useActionState(saveCredential, null);
  return (
    <form action={action} className="grid max-w-xl gap-2">
      <select name="provider" className="h-9 rounded-md border bg-background px-2 text-sm">
        {["openrouter", "gemini", "anthropic", "xai", "bedrock", "openai"].map((p) => <option key={p}>{p}</option>)}
      </select>
      <Input name="label" placeholder="Nombre (ej. mi OpenRouter)" />
      <Input name="model" placeholder="Modelo LiteLLM (ej. openrouter/anthropic/claude-sonnet-4)" required />
      <Input name="api_key" type="password" placeholder="API key" autoComplete="off" />
      <details className="text-sm">
        <summary className="cursor-pointer text-muted-foreground">Bedrock / endpoint propio</summary>
        <div className="mt-2 grid gap-2">
          <Input name="aws_access_key_id" placeholder="AWS access key id" autoComplete="off" />
          <Input name="aws_secret_access_key" type="password" placeholder="AWS secret access key" autoComplete="off" />
          <Input name="aws_region_name" placeholder="AWS region (us-east-1)" />
          <Input name="api_base" placeholder="api_base (LiteLLM proxy, etc.)" />
        </div>
      </details>
      {error && <p className="text-sm text-destructive">{error}</p>}
      <Button type="submit" disabled={pending}>Guardar (se cifra en el servidor)</Button>
    </form>
  );
}
