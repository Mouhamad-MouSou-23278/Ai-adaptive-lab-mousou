"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Box, Layers, LogOut, Plus, TerminalSquare } from "lucide-react";
import { useAuthStore } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

export function AppShell({
  title,
  subtitle,
  children,
}: {
  title?: string;
  subtitle?: string;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuthStore();

  const isInstructor = user?.role === "instructor" || user?.role === "admin";

  const navLinkClass = (href: string) =>
    `inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
      pathname === href
        ? "bg-slate-900 text-white"
        : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
    }`;

  return (
    <div className="min-h-screen bg-[#F6F8FA] text-slate-900">
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-7xl items-center justify-between px-6">
          <div className="flex items-center gap-6">
            <Link href="/dashboard" className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-white">
                <TerminalSquare className="h-4 w-4" />
              </div>
              <div className="leading-tight">
                <span className="block text-sm font-semibold tracking-tight text-slate-900">
                  LabCloud
                </span>
                <span className="block text-[11px] text-slate-500">
                  Isolated Academic Sandboxes
                </span>
              </div>
            </Link>

            {user && (
              <nav className="hidden items-center gap-1 md:flex">
                <Link href="/dashboard" className={navLinkClass("/dashboard")}>
                  <Layers className="h-4 w-4" />
                  {isInstructor ? "Labs Console" : "Virtual Labs"}
                </Link>
                {isInstructor && (
                  <>
                    <Link
                      href="/instructor/lab-setup"
                      className={navLinkClass("/instructor/lab-setup")}
                    >
                      <Plus className="h-4 w-4" />
                      Lab Setup Wizard
                    </Link>
                    <Link
                      href="/instructor/templates"
                      className={navLinkClass("/instructor/templates")}
                    >
                      <Box className="h-4 w-4" />
                      Template Registry
                    </Link>
                  </>
                )}
              </nav>
            )}
          </div>

          {user && (
            <div className="flex items-center gap-3">
              <div className="hidden text-right sm:block">
                <div className="text-xs font-medium text-slate-900">{user.full_name}</div>
                <div className="text-[11px] text-slate-500">{user.email}</div>
              </div>
              <Badge variant={isInstructor ? "default" : "success"} className="capitalize">
                {user.role}
              </Badge>
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  logout();
                  router.push("/login");
                }}
                className="gap-1.5"
              >
                <LogOut className="h-3.5 w-3.5" />
                Sign Out
              </Button>
            </div>
          )}
        </div>
      </header>

      {(title || subtitle) && (
        <div className="border-b border-slate-200 bg-white">
          <div className="mx-auto max-w-7xl px-6 py-5">
            {title && <h1 className="text-xl font-semibold tracking-tight text-slate-900">{title}</h1>}
            {subtitle && <p className="mt-1 text-sm text-slate-500">{subtitle}</p>}
          </div>
        </div>
      )}

      <main className="mx-auto max-w-7xl px-6 py-6">{children}</main>
    </div>
  );
}
