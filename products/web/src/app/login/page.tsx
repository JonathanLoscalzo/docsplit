import { getTranslations } from "next-intl/server";
import { redirect } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Scissors } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { LocaleSwitcher } from "@/components/locale-switcher";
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
  const t = await getTranslations("login");
  return (
    <main className="relative flex min-h-screen items-center justify-center p-4">
      <div className="absolute right-4 top-4"><LocaleSwitcher /></div>
      <Card className="w-full max-w-sm">
        <CardHeader className="items-center text-center">
          <span className="mb-2 flex size-10 items-center justify-center rounded-lg bg-primary text-primary-foreground">
            <Scissors className="size-5" />
          </span>
          <CardTitle className="text-xl">docsplit</CardTitle>
          <CardDescription>{t("subtitle")}</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {error && <p className="text-sm text-destructive">{t("error")}</p>}
          <form action={github}>
            <Button type="submit" className="w-full">{t("github")}</Button>
          </form>
          {DEV && (
            <form action={password} className="space-y-2 border-t pt-4">
              <p className="text-xs text-muted-foreground">{t("devOnly")}</p>
              <Input name="email" type="email" placeholder={t("email")} required />
              <Input name="password" type="password" placeholder={t("password")} required />
              <Button type="submit" variant="outline" className="w-full">{t("enter")}</Button>
            </form>
          )}
        </CardContent>
      </Card>
    </main>
  );
}
