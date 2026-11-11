import { notFound } from "next/navigation";
import { createClient } from "@/lib/supabase/server";
import type { Run } from "@/lib/types";
import { RunView } from "./run-view";

export default async function RunPage({ params }: PageProps<"/runs/[id]">) {
  const { id } = await params;
  const supabase = await createClient();
  const { data: run } = await supabase
    .from("runs").select("*, packets(filename,storage_path)").eq("id", id)
    .maybeSingle<Run & { packets: { filename: string; storage_path: string } }>();
  if (!run) notFound();
  const { data: signed } = await supabase.storage.from("packets").createSignedUrl(run.packets.storage_path, 3600);
  return <RunView initial={run} filename={run.packets.filename} pdfUrl={signed?.signedUrl ?? null} />;
}
