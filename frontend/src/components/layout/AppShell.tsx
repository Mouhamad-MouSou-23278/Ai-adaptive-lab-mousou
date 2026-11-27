"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BarChart3,
  BookOpen,
  Box,
  Database,
  GraduationCap,
  Layers,
  LogOut,
  Plus,
  ShieldCheck,
  Sparkles,
  TerminalSquare,
  UserCircle2,
} from "lucide-react";
import { useAuthStore } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { ThemeSwitcher } from "@/components/ui/ThemeSwitcher";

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

  const navLinkClass = (href: string, exact = false) => {
    const active = exact ? pathname === href : pathname === href || pathname.startsWith(`${href}/`);
    return `inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition-all ${
      active
        ? "bg-gradient-to-r from-indigo-600 to-violet-600 text-white shadow-sm"
        : "text-slate-600 hover:bg-indigo-50 hover:text-indigo-700"
    }`;
  };

  return (
    <div className="min-h-screen themed-canvas">
      <header className="sticky top-0 z-20 border-b border-indigo-100/80 bg-white/90 backdrop-blur-md">
        <div className="mx-auto flex h-15 max-w-7xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-5">
            <Link href="/dashboard" className="flex items-center gap-2.5 group shrink-0">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-600 via-violet-600 to-cyan-500 text-white shadow-sm group-hover:scale-105 transition-transform">
                <TerminalSquare className="h-4.5 w-4.5" />
              </div>
              <div className="leading-tight">
                <span className="flex items-center gap-1.5 text-sm font-bold tracking-tight text-slate-900">
                  LabCloud Studio
                  <span className="inline-flex items-center rounded bg-indigo-50 px-1.5 py-0.2 text-[10px] font-semibold text-indigo-700 border border-indigo-100">
                    Adaptive v2
                  </span>
                </span>
                <span className="block text-[11px] text-slate-500">
                  Code + PostgreSQL + Adaptive Learning
                </span>
              </div>
            </Link>

            {user && (
              <nav className="hidden items-center gap-1 md:flex">
                <Link href="/dashboard" className={navLinkClass("/dashboard", true)}>
                  <Layers className="h-3.5 w-3.5" />
                  {isInstructor ? "Labs Console" : "Virtual Labs"}
                </Link>
                <Link href="/courses" className={navLinkClass("/courses")}>
                  <BookOpen className="h-3.5 w-3.5" />
                  Courses
                </Link>
                <Link href="/profile" className={navLinkClass("/profile", true)}>
                  <UserCircle2 className="h-3.5 w-3.5" />
                  Learner Profile
                </Link>
                {isInstructor && (
                  <>
                    <Link
                      href="/instructor/course-design"
                      className={navLinkClass("/instructor/course-design")}
                    >
                      <GraduationCap className="h-3.5 w-3.5" />
                      Course Design
                    </Link>
                    <Link
                      href="/instructor/lab-setup"
                      className={navLinkClass("/instructor/lab-setup", true)}
                    >
                      <Plus className="h-3.5 w-3.5" />
                      Lab Setup
                    </Link>
                    <Link
                      href="/instructor/templates"
                      className={navLinkClass("/instructor/templates", true)}
                    >
                      <Box className="h-3.5 w-3.5" />
                      Templates
                    </Link>
                    <Link
                      href="/instructor/analytics"
                      className={navLinkClass("/instructor/analytics")}
                    >
                      <BarChart3 className="h-3.5 w-3.5" />
                      Analytics
                    </Link>
                  </>
                )}
              </nav>
            )}
          </div>

          {user && (
            <div className="flex items-center gap-2.5">
              <ThemeSwitcher compact />
              <div className="hidden items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50/70 px-2.5 py-1 text-[11px] font-medium text-emerald-700 xl:inline-flex">
                <ShieldCheck className="h-3.5 w-3.5" />
                Zero-Trust Sandbox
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
                <span className="hidden sm:inline">Sign Out</span>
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
                BKT + ML Adaptive
              </span>
            </div>
          </div>
        </div>
      )}

      <main className="mx-auto max-w-7xl px-6 py-6">{children}</main>
    </div>
  );
}
