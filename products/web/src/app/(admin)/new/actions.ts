"use server";

import { createClient } from "@/lib/supabase/server";
import { parseChecklist } from "@/lib/types";

export async function startRun(packetId: string, checklistText: string, credentialId?: string): Promise<{ runId?: string; error?: string }> {
  try {
    const checklist = parseChecklist(checklistText);
    const supabase = await createClient();
    const { data: { session } } = await supabase.auth.getSession();
    if (!session) return { error: "Sesión expirada" };
    const res = await fetch(`${process.env.ENGINE_URL}/v1/runs`, {
      method: "POST",
      headers: { "content-type": "application/json", authorization: `Bearer ${session.access_token}` },
      body: JSON.stringify({ packet_id: packetId, checklist, credential_id: credentialId || undefined }),
    });
    if (!res.ok) return { error: `Motor: ${res.status} ${(await res.text()).slice(0, 200)}` };
    return { runId: (await res.json()).run_id };
  } catch (e) {
    return { error: e instanceof Error ? e.message : String(e) };
  }
}
