import { notFound } from "next/navigation";
import { createClient } from "@/lib/supabase/server";
import type { Revision, Run } from "@/lib/types";
import { RunView } from "./run-view";

export default async function RunPage({ params }: PageProps<"/runs/[id]">) {
  const { id } = await params;
  const supabase = await createClient();
  const { data: run } = await supabase
    .from("runs").select("*, packets(filename,storage_path)").eq("id", id)
    .maybeSingle<Run & { packets: { filename: string; storage_path: string } }>();
  if (!run) notFound();
  const { data: signed } = await supabase.storage.from("packets").createSignedUrl(run.packets.storage_path, 3600);
  const { data: revision } = await supabase
    .from("run_revisions").select("id,status,documents,created_at").eq("run_id", id)
    .order("created_at", { ascending: false }).limit(1).maybeSingle<Revision>();
  return <RunView initial={run} filename={run.packets.filename} pdfUrl={signed?.signedUrl ?? null} initialRevision={revision} />;
}
