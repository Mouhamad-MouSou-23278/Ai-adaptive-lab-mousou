"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { ShieldCheck, Sparkles, TerminalSquare, UserCheck } from "lucide-react";
import { getMe, login } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export default function LoginPage() {
  const router = useRouter();
  const setAuth = useAuthStore((s) => s.setAuth);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const performLogin = async (loginEmail: string, loginPass: string) => {
    setError(null);
    setLoading(true);
    try {
      const token = await login(loginEmail, loginPass);
      localStorage.setItem("token", token);
      const user = await getMe();
      setAuth(token, user);
      router.push(user.role === "student" ? "/courses" : "/courses");
    } catch {
      setError("Invalid email or password.");
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await performLogin(email, password);
  };

  return (
    <main className="flex min-h-screen flex-col items-center justify-center academic-hero-bg p-4">
      <Link href="/" className="mb-5 flex items-center gap-2.5">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl themed-accent-btn shadow-md">
          <TerminalSquare className="h-5 w-5" />
        </div>
        <div>
          <span className="text-base font-bold tracking-tight block">LabCloud Studio</span>
          <span className="text-[11px] block" style={{ color: "var(--text-muted)" }}>
            Adaptive Virtual Labs · Éducathon de l&apos;IA 2026
          </span>
        </div>
      </Link>

      <Card className="w-full max-w-md shadow-lg">
        <CardHeader className="themed-muted">
          <CardTitle className="flex items-center justify-between">
            <span>Sign in to Studio</span>
            <ShieldCheck className="h-4 w-4 text-emerald-600" />
          </CardTitle>
          <p className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
            Enter your credentials or launch a seeded benchmark showcase account below.
          </p>
        </CardHeader>
        <CardContent className="space-y-5 pt-5">
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="email">Email</Label>
              <Input
                id="email"
                type="email"
                placeholder="name@university.edu"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="password">Password</Label>
              <Input
                id="password"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>
            {error && (
              <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                {error}
              </div>
            )}
            <Button type="submit" className="w-full" disabled={loading}>
              {loading ? "Signing in..." : "Sign In"}
            </Button>
          </form>

          {/* One-Click Presentation / Demo Accounts */}
          <div className="rounded-xl border p-3.5 space-y-2 themed-muted">
            <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider">
              <Sparkles className="h-3.5 w-3.5 text-emerald-600" />
              Quick Demo &amp; Benchmark Accounts
            </div>
            <div className="grid grid-cols-1 gap-1.5">
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={loading}
                onClick={() => performLogin("test@gmail.com", "test23278")}
                className="justify-between text-xs h-8"
              >
                <span className="flex items-center gap-1.5 font-semibold">
                  <UserCheck className="h-3.5 w-3.5 text-emerald-600" />
                  Showcase Test Account (Full Studio)
                </span>
                <span className="font-mono text-[10px] opacity-75">test@gmail.com</span>
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={loading}
                onClick={() => performLogin("student_a@labcloud.edu", "test23278")}
                className="justify-between text-xs h-8"
              >
                <span>Student A (Beginner · Visual + Arabic)</span>
                <span className="font-mono text-[10px] opacity-75">student_a</span>
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={loading}
                onClick={() => performLogin("student_b@labcloud.edu", "test23278")}
                className="justify-between text-xs h-8"
              >
                <span>Student B (Accelerated Java OOP)</span>
                <span className="font-mono text-[10px] opacity-75">student_b</span>
              </Button>
            </div>
          </div>

          <p className="text-center text-sm" style={{ color: "var(--text-muted)" }}>
            Need an account?{" "}
            <Link href="/register" className="font-semibold hover:underline" style={{ color: "var(--accent-primary)" }}>
              Create account
            </Link>
          </p>
        </CardContent>
      </Card>
    </main>
  );
}
