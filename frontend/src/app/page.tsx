"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { Cpu, Lock, ShieldCheck, TerminalSquare } from "lucide-react";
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
    <div className="min-h-screen bg-[#F6F8FA] text-slate-900 flex flex-col">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-white">
              <TerminalSquare className="h-4 w-4" />
            </div>
            <span className="text-sm font-semibold tracking-tight">LabCloud Workspace</span>
          </div>
          <div className="flex items-center gap-2">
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

      <main className="mx-auto flex max-w-5xl flex-1 flex-col items-center justify-center px-6 py-16 text-center">
        <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-slate-700 shadow-sm">
          <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
          Ephemeral Docker Sandboxes · Fixed Template Registry
        </span>

        <h1 className="mt-6 text-4xl font-bold tracking-tight text-slate-900 sm:text-5xl">
          Virtual Coding Labs for University Courses
        </h1>
        <p className="mt-4 max-w-2xl text-base text-slate-600">
          Instructors configure reproducible lab environments through AI-assisted schema
          validation. Students code in browser IDEs and execute inside isolated, non-root
          Docker containers with live interactive WebSocket I/O.
        </p>

        <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
          <Link href="/login">
            <Button size="lg">Open Workspace Console</Button>
          </Link>
          <Link href="/register">
            <Button variant="outline" size="lg">
              Register as Instructor or Student
            </Button>
          </Link>
        </div>

        <div className="mt-14 grid w-full grid-cols-1 gap-4 text-left sm:grid-cols-3">
          <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
            <Cpu className="h-5 w-5 text-slate-800" />
            <h2 className="mt-3 text-sm font-semibold">Instructor Config Wizard</h2>
            <p className="mt-1 text-xs text-slate-600 leading-relaxed">
              Describe your Java, Python, C++, or Node.js lab. The AI extracts configuration
              into fixed templates while backend validation blocks unsafe settings.
            </p>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
            <TerminalSquare className="h-5 w-5 text-slate-800" />
            <h2 className="mt-3 text-sm font-semibold">Student Cloud IDE</h2>
            <p className="mt-1 text-xs text-slate-600 leading-relaxed">
              Persistent multi-file workspace with Monaco editor, authoritative compiler
              diagnostics, and live WebSocket stdin/stdout streaming for Java Scanner.
            </p>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
            <Lock className="h-5 w-5 text-slate-800" />
            <h2 className="mt-3 text-sm font-semibold">Zero-Trust Sandbox</h2>
            <p className="mt-1 text-xs text-slate-600 leading-relaxed">
              Every run spawns an ephemeral non-root container with no network, read-only
              rootfs, dropped capabilities, and strict CPU/memory/PID/time limits.
            </p>
          </div>
        </div>
      </main>
    </div>
  );
}
