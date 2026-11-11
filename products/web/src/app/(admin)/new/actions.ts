"use server";

import { createClient } from "@/lib/supabase/server";
import { parseChecklist } from "@/lib/types";

type StartRun = {
  packetId: string;
  checklistId?: string; // a checklist from the library: the engine reads it from the DB
  checklistText?: string; // or an inline one (JSON typed in the form)
  saveAs?: string; // with an inline checklist: also save it to the library under this name
  credentialId?: string;
};

export async function startRun(input: StartRun): Promise<{ runId?: string; error?: string }> {
  try {
    const supabase = await createClient();
    const { data: { session } } = await supabase.auth.getSession();
    if (!session) return { error: "Sesión expirada" };

    let checklistId = input.checklistId;
    let checklist: ReturnType<typeof parseChecklist> | undefined;
    if (!checklistId) {
      checklist = parseChecklist(input.checklistText ?? "");
      const name = input.saveAs?.trim();
      if (name) {
        const { data, error } = await supabase.from("checklists").insert({ name, items: checklist.items }).select("id").single();
        if (error) return { error: `No se pudo guardar el checklist: ${error.message}` };
        checklistId = data.id; // from now on the run uses the saved one, like any other
        checklist = undefined;
      }
    }

    const res = await fetch(`${process.env.ENGINE_URL}/v1/runs`, {
      method: "POST",
      headers: { "content-type": "application/json", authorization: `Bearer ${session.access_token}` },
      body: JSON.stringify({
        packet_id: input.packetId,
        checklist_id: checklistId,
        checklist,
        credential_id: input.credentialId || undefined,
      }),
    });
    if (!res.ok) return { error: `Motor: ${res.status} ${(await res.text()).slice(0, 200)}` };
    return { runId: (await res.json()).run_id };
  } catch (e) {
    return { error: e instanceof Error ? e.message : String(e) };
  }
}
