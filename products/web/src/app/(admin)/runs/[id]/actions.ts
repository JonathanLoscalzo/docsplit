"use server";

import { revalidatePath } from "next/cache";
import { createClient } from "@/lib/supabase/server";

/** Deletes a PDF everywhere: the Storage object first, then its packet (runs go with it, by FK cascade). */
export async function deleteFile(packetId: string): Promise<{ error?: string }> {
  const supabase = await createClient();
  const { data: packet, error: readError } = await supabase
    .from("packets")
    .select("storage_path")
    .eq("id", packetId)
    .maybeSingle();
  if (readError) return { error: readError.message };
  if (!packet) return { error: "El archivo ya no existe" };

  // Storage first: if it fails we keep the row, so nothing is left orphaned without us knowing.
  const { error: storageError } = await supabase.storage.from("packets").remove([packet.storage_path]);
  if (storageError) return { error: `No se pudo borrar el PDF: ${storageError.message}` };

  const { error } = await supabase.from("packets").delete().eq("id", packetId);
  if (error) return { error: `No se pudo borrar el registro: ${error.message}` };

  revalidatePath("/runs");
  return {};
}
