import Link from "next/link";
import { redirect } from "next/navigation";
import { FileText, History, KeyRound, ListChecks, Scissors } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Sidebar, SidebarContent, SidebarFooter, SidebarGroup, SidebarHeader, SidebarInset,
  SidebarMenu, SidebarMenuButton, SidebarMenuItem, SidebarProvider, SidebarTrigger,
} from "@/components/ui/sidebar";
import { ThemeToggle } from "@/components/theme-toggle";
import { createClient } from "@/lib/supabase/server";

const NAV = [
  { href: "/new", label: "Nueva división", icon: FileText },
  { href: "/runs", label: "Historial", icon: History },
  { href: "/checklists", label: "Checklists", icon: ListChecks },
  { href: "/credentials", label: "Credenciales", icon: KeyRound },
];

export default async function AdminLayout({ children }: LayoutProps<"/">) {
  const supabase = await createClient();
  const { data: { user } } = await supabase.auth.getUser();
  if (!user) redirect("/login");
  // RLS lets a user read only their own row in `admins`: no row = not a super-admin
  const { data: admin } = await supabase.from("admins").select("email").maybeSingle();

  if (!admin) {
    return (
      <main className="flex min-h-screen flex-col items-center justify-center gap-3">
        <p>{user.email} no es super-admin.</p>
        <form action="/auth/signout" method="post"><Button type="submit" variant="outline">Salir</Button></form>
      </main>
    );
  }

  return (
    <SidebarProvider>
      <Sidebar>
        <SidebarHeader className="flex-row items-center gap-2 px-4 py-4">
          <span className="flex size-7 items-center justify-center rounded-md bg-primary text-primary-foreground"><Scissors className="size-4" /></span>
          <span className="text-base font-semibold tracking-tight">docsplit</span>
        </SidebarHeader>
        <SidebarContent>
          <SidebarGroup>
            <SidebarMenu>
              {NAV.map(({ href, label, icon: Icon }) => (
                <SidebarMenuItem key={href}>
                  <SidebarMenuButton render={<Link href={href} />}>
                    <Icon />
                    {label}
                  </SidebarMenuButton>
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
          </SidebarGroup>
        </SidebarContent>
        <SidebarFooter className="gap-2 p-3 text-xs text-muted-foreground">
          <span className="truncate">{admin.email}</span>
          <form action="/auth/signout" method="post"><Button type="submit" variant="outline" size="sm" className="w-full">Salir</Button></form>
        </SidebarFooter>
      </Sidebar>
      <SidebarInset className="min-w-0">
        <header className="flex h-12 items-center justify-between border-b bg-background px-3">
          <SidebarTrigger />
          <ThemeToggle />
        </header>
        <div className="mx-auto w-full min-w-0 max-w-6xl p-6 lg:p-8">{children}</div>
      </SidebarInset>
    </SidebarProvider>
  );
}
