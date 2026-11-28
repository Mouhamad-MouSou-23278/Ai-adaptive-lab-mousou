"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BarChart3,
  BookOpen,
  Box,
  GraduationCap,
  Languages,
  Layers,
  LogOut,
  TerminalSquare,
  UserCircle2,
} from "lucide-react";
import { useAuthStore } from "@/lib/auth";
import { useThemeStore } from "@/lib/theme";
import { Button } from "@/components/ui/button";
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
  const { uiLang, setUiLang } = useThemeStore();

  const isInstructor = user?.role === "instructor" || user?.role === "admin";

  const navLinkClass = (href: string, extraMatches: string[] = []) => {
    const active =
      pathname === href ||
      pathname.startsWith(`${href}/`) ||
      extraMatches.some((p) => pathname.startsWith(p));
    return `inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-all whitespace-nowrap ${
      active
        ? "themed-accent-btn shadow-xs"
        : "text-slate-600 hover:bg-black/5"
    }`;
  };

  const cycleLang = () => {
    const next = uiLang === "bilingual" ? "en" : uiLang === "en" ? "ar" : "bilingual";
    setUiLang(next);
  };

  const langLabel = uiLang === "ar" ? "العربية" : uiLang === "bilingual" ? "EN + عربي" : "EN";

  return (
    <div className="min-h-screen themed-canvas">
      <header className="sticky top-0 z-20 border-b backdrop-blur-md">
        <div className="mx-auto flex h-14 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6">
          <div className="flex items-center gap-5 min-w-0">
            <Link href={isInstructor ? "/instructor/analytics" : "/courses"} className="flex items-center gap-2.5 shrink-0">
              <div className="flex h-8 w-8 items-center justify-center rounded-xl themed-accent-btn shadow-xs">
                <TerminalSquare className="h-4 w-4" />
              </div>
              <div className="leading-tight hidden sm:block">
                <span className="text-sm font-bold tracking-tight block">LabCloud Studio</span>
                <span className="text-[10px]" style={{ color: "var(--text-muted)" }}>
                  Adaptive Labs · Educathon 2026
                </span>
              </div>
            </Link>

            {user && (
              <nav className="flex items-center gap-1 overflow-x-auto">
                <Link href="/courses" className={navLinkClass("/courses")}>
                  <BookOpen className="h-3.5 w-3.5" />
                  Learning Studio
                </Link>
                <Link href="/dashboard" className={navLinkClass("/dashboard")}>
                  <Layers className="h-3.5 w-3.5" />
                  Virtual Labs
                </Link>
                <Link href="/profile" className={navLinkClass("/profile")}>
                  <UserCircle2 className="h-3.5 w-3.5" />
                  Profile
                </Link>
                {isInstructor && (
                  <>
                    <Link
                      href="/instructor/course-design"
                      className={navLinkClass("/instructor/course-design", ["/instructor/lab-setup"])}
                    >
                      <GraduationCap className="h-3.5 w-3.5" />
                      Instructor Studio
                    </Link>
                    <Link
                      href="/instructor/analytics"
                      className={navLinkClass("/instructor/analytics")}
                    >
                      <BarChart3 className="h-3.5 w-3.5" />
                      Analytics &amp; Benchmark
                    </Link>
                    <Link
                      href="/instructor/templates"
                      className={navLinkClass("/instructor/templates")}
                    >
                      <Box className="h-3.5 w-3.5" />
                      Templates
                    </Link>
                  </>
                )}
              </nav>
            )}
          </div>

          {user && (
            <div className="flex items-center gap-2 shrink-0">
              <button
                type="button"
                onClick={cycleLang}
                title="Switch Explanation Language (EN / Arabic / Bilingual)"
                className="inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[11px] font-semibold themed-surface hover:opacity-90 cursor-pointer"
              >
                <Languages className="h-3.5 w-3.5" />
                <span>{langLabel}</span>
              </button>
              <ThemeSwitcher compact />
              <div className="hidden text-right lg:block pl-1">
                <div className="text-xs font-semibold leading-none">{user.full_name}</div>
                <div className="text-[10px] mt-0.5 capitalize" style={{ color: "var(--text-muted)" }}>
                  {user.role}
                </div>
              </div>
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  logout();
                  router.push("/login");
                }}
                className="h-8 px-2.5 gap-1"
              >
                <LogOut className="h-3.5 w-3.5" />
                <span className="hidden md:inline text-xs">Exit</span>
              </Button>
            </div>
          )}
        </div>
      </header>

      {(title || subtitle) && (
        <div className="border-b themed-muted">
          <div className="mx-auto max-w-7xl px-6 py-4">
            {title && <h1 className="text-lg sm:text-xl font-bold tracking-tight">{title}</h1>}
            {subtitle && (
              <p className="mt-1 text-xs sm:text-sm" style={{ color: "var(--text-muted)" }}>
                {subtitle}
              </p>
            )}
          </div>
        </div>
      )}

      <main className="mx-auto max-w-7xl px-4 sm:px-6 py-6">{children}</main>
    </div>
  );
}
