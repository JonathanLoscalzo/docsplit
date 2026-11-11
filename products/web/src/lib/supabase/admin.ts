import "server-only";
import { createClient } from "@supabase/supabase-js";

// service role: bypasses RLS. Only for writes the browser must not do (e.g. secrets). Never import from a client component.
export const adminClient = () =>
  createClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.SUPABASE_SERVICE_KEY!);
