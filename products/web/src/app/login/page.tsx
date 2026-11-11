import { redirect } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Scissors } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { createClient } from "@/lib/supabase/server";

const DEV = process.env.NODE_ENV !== "production";

async function github() {
  "use server";
  const supabase = await createClient();
  const origin = process.env.NEXT_PUBLIC_SITE_URL ?? "http://127.0.0.1:3000";
  const { data } = await supabase.auth.signInWithOAuth({
    provider: "github",
    options: { redirectTo: `${origin}/auth/callback` },
  });
  if (data.url) redirect(data.url);
  redirect("/login?error=auth");
}

// Local dev only: lets you sign in without a GitHub OAuth app.
async function password(form: FormData) {
  "use server";
  if (!DEV) return;
  const supabase = await createClient();
  const email = String(form.get("email"));
  const pass = String(form.get("password"));
  let { error } = await supabase.auth.signInWithPassword({ email, password: pass });
  if (error) ({ error } = await supabase.auth.signUp({ email, password: pass }));
  redirect(error ? "/login?error=auth" : "/");
}

export default async function Login({ searchParams }: PageProps<"/login">) {
  const { error } = await searchParams;
  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <Card className="w-full max-w-sm">
        <CardHeader className="items-center text-center">
          <span className="mb-2 flex size-10 items-center justify-center rounded-lg bg-primary text-primary-foreground">
            <Scissors className="size-5" />
          </span>
          <CardTitle className="text-xl">docsplit</CardTitle>
          <CardDescription>Acceso solo para super-admins.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {error && <p className="text-sm text-destructive">No se pudo iniciar sesión.</p>}
          <form action={github}>
            <Button type="submit" className="w-full">Entrar con GitHub</Button>
          </form>
          {DEV && (
            <form action={password} className="space-y-2 border-t pt-4">
              <p className="text-xs text-muted-foreground">Solo desarrollo local</p>
              <Input name="email" type="email" placeholder="email" required />
              <Input name="password" type="password" placeholder="password" required />
              <Button type="submit" variant="outline" className="w-full">Entrar</Button>
            </form>
          )}
        </CardContent>
      </Card>
    </main>
  );
}
