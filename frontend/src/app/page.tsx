"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  Bot,
  Cpu,
  Database,
  Lock,
  ShieldCheck,
  Sparkles,
  TerminalSquare,
  Workflow,
} from "lucide-react";
import { useAuthStore } from "@/lib/auth";
import { Button } from "@/components/ui/button";

export default function HomePage() {
  const router = useRouter();
  const { user, loading } = useAuthStore();

  useEffect(() => {
    if (!loading && user) {
      router.replace("/dashboard");
    }
  }, [loading, user, router]);

  return (
    <div className="min-h-screen academic-hero-bg text-slate-900 flex flex-col">
      <header className="border-b border-indigo-100/80 bg-white/85 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-600 via-violet-600 to-cyan-500 text-white shadow-sm">
              <TerminalSquare className="h-4.5 w-4.5" />
            </div>
            <div>
              <span className="text-sm font-bold tracking-tight text-slate-900 block">
                LabCloud Studio
              </span>
              <span className="text-[11px] text-slate-500 block">
                Academic Code &amp; Database Sandboxes
              </span>
            </div>
          </div>
          <div className="flex items-center gap-2.5">
            <Link href="/login">
              <Button variant="ghost" size="sm">
                Sign In
              </Button>
            </Link>
            <Link href="/register">
              <Button size="sm">Create Account</Button>
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto flex max-w-6xl flex-1 flex-col items-center justify-center px-6 py-16 text-center">
        <span className="inline-flex items-center gap-2 rounded-full border border-indigo-200 bg-white/90 px-3.5 py-1.5 text-xs font-semibold text-indigo-700 shadow-sm">
          <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
          Ephemeral Docker Sandboxes · Isolated PostgreSQL 16 Schemas · AI IDE Studio
        </span>

        <h1 className="mt-6 text-4xl font-extrabold tracking-tight text-slate-900 sm:text-5xl lg:text-6xl leading-tight">
          Virtual{" "}
          <span className="bg-gradient-to-r from-indigo-600 via-violet-600 to-cyan-600 bg-clip-text text-transparent">
            Code &amp; Database
          </span>{" "}
          Labs for Modern Courses
        </h1>
        <p className="mt-5 max-w-2xl text-base text-slate-600 leading-relaxed">
          Instructors configure reproducible Java, OOP, Python, and PostgreSQL labs through an
          AI-assisted schema validator. Students develop in a smart cloud IDE with live SQL
          tables, WebSocket I/O, and human-approved AI optimization &amp; auto-fix.
        </p>

        <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
          <Link href="/login">
            <Button size="lg" className="gap-2">
              <Sparkles className="h-4 w-4" />
              Open Workspace Console
            </Button>
          </Link>
          <Link href="/register">
            <Button variant="outline" size="lg">
              Register as Instructor or Student
            </Button>
          </Link>
        </div>

        <div className="mt-14 grid w-full grid-cols-1 gap-4 text-left sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-indigo-100 bg-white/95 p-5 shadow-sm hover:shadow-md transition-shadow">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
              <Cpu className="h-5 w-5" />
            </div>
            <h2 className="mt-3.5 text-sm font-semibold text-slate-900">
              Guided AI Lab Setup
            </h2>
            <p className="mt-1.5 text-xs text-slate-600 leading-relaxed">
              The AI analyzes course needs, asks friendly clarification choices, and fills fixed
              database-stored templates — never raw Dockerfiles.
            </p>
          </div>

          <div className="rounded-xl border border-cyan-100 bg-white/95 p-5 shadow-sm hover:shadow-md transition-shadow">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-cyan-50 text-cyan-700">
              <Database className="h-5 w-5" />
            </div>
            <h2 className="mt-3.5 text-sm font-semibold text-slate-900">
              Live PostgreSQL Studio
            </h2>
            <p className="mt-1.5 text-xs text-slate-600 leading-relaxed">
              Every student receives an isolated PostgreSQL DB. Run pure SQL files or Java JDBC
              and watch tables update live via WebSocket.
            </p>
          </div>

          <div className="rounded-xl border border-violet-100 bg-white/95 p-5 shadow-sm hover:shadow-md transition-shadow">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-violet-50 text-violet-700">
              <Bot className="h-5 w-5" />
            </div>
            <h2 className="mt-3.5 text-sm font-semibold text-slate-900">
              Human-in-the-Loop AI
            </h2>
            <p className="mt-1.5 text-xs text-slate-600 leading-relaxed">
              Explain selected code, optimize for security &amp; clean code, read terminal errors in
              chat, or Auto-Fix — always with Accept / Reject diff control.
            </p>
          </div>

          <div className="rounded-xl border border-emerald-100 bg-white/95 p-5 shadow-sm hover:shadow-md transition-shadow">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-emerald-50 text-emerald-700">
              <Lock className="h-5 w-5" />
            </div>
            <h2 className="mt-3.5 text-sm font-semibold text-slate-900">
              Zero-Trust Isolation
            </h2>
            <p className="mt-1.5 text-xs text-slate-600 leading-relaxed">
              Non-root uid=1000 containers, read-only rootfs, dropped capabilities, internal DB
              bridge, and strict cross-student DB boundaries.
            </p>
          </div>
        </div>

        <div className="mt-10 flex items-center gap-2 text-xs text-slate-500">
          <Workflow className="h-3.5 w-3.5 text-indigo-500" />
          Supports Single-File Java · Multi-File OOP Java · Pure SQL Scripts · Java + PostgreSQL JDBC
        </div>
      </main>
    </div>
  );
}
