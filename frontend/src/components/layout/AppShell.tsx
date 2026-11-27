"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Box, Database, Layers, LogOut, Plus, ShieldCheck, Sparkles, TerminalSquare } from "lucide-react";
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
    `inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition-all ${
      pathname === href
        ? "bg-gradient-to-r from-indigo-600 to-violet-600 text-white shadow-sm"
        : "text-slate-600 hover:bg-indigo-50 hover:text-indigo-700"
    }`;

  return (
    <div className="min-h-screen bg-[#f4f6fb] text-slate-900">
      <header className="sticky top-0 z-20 border-b border-indigo-100/80 bg-white/90 backdrop-blur-md">
        <div className="mx-auto flex h-15 max-w-7xl items-center justify-between px-6">
          <div className="flex items-center gap-6">
            <Link href="/dashboard" className="flex items-center gap-2.5 group">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-600 via-violet-600 to-cyan-500 text-white shadow-sm group-hover:scale-105 transition-transform">
                <TerminalSquare className="h-4.5 w-4.5" />
              </div>
              <div className="leading-tight">
                <span className="flex items-center gap-1.5 text-sm font-bold tracking-tight text-slate-900">
                  LabCloud Studio
                  <span className="inline-flex items-center rounded bg-indigo-50 px-1.5 py-0.2 text-[10px] font-semibold text-indigo-700 border border-indigo-100">
                    v2
                  </span>
                </span>
                <span className="block text-[11px] text-slate-500">
                  Code + PostgreSQL Sandboxes
                </span>
              </div>
            </Link>

            {user && (
              <nav className="hidden items-center gap-1.5 md:flex">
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
              <div className="hidden items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50/70 px-2.5 py-1 text-[11px] font-medium text-emerald-700 lg:inline-flex">
                <ShieldCheck className="h-3.5 w-3.5" />
                Zero-Trust Isolation
              </div>
              <div className="hidden text-right sm:block">
                <div className="text-xs font-semibold text-slate-900">{user.full_name}</div>
                <div className="text-[11px] text-slate-500">{user.email}</div>
              </div>
              <Badge variant={isInstructor ? "indigo" : "teal"} className="capitalize">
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
        <div className="border-b border-indigo-100/70 bg-gradient-to-r from-white via-indigo-50/40 to-cyan-50/40">
          <div className="mx-auto max-w-7xl px-6 py-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <div>
              {title && (
                <h1 className="text-xl font-bold tracking-tight text-slate-900">{title}</h1>
              )}
              {subtitle && <p className="mt-1 text-sm text-slate-600">{subtitle}</p>}
            </div>
            <div className="flex items-center gap-2 text-xs text-slate-500">
              <span className="inline-flex items-center gap-1 rounded-full bg-white px-2.5 py-1 border border-slate-200 shadow-2xs">
                <Database className="h-3.5 w-3.5 text-cyan-600" />
                PostgreSQL 16
              </span>
              <span className="inline-flex items-center gap-1 rounded-full bg-white px-2.5 py-1 border border-slate-200 shadow-2xs">
                <Sparkles className="h-3.5 w-3.5 text-violet-600" />
                AI Guided
              </span>
            </div>
          </div>
        </div>
      )}

      <main className="mx-auto max-w-7xl px-6 py-6">{children}</main>
    </div>
  );
}
