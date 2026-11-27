"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { ShieldCheck, TerminalSquare } from "lucide-react";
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

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const token = await login(email, password);
      localStorage.setItem("token", token);
      const user = await getMe();
      setAuth(token, user);
      router.push("/dashboard");
    } catch {
      setError("Invalid email or password.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="flex min-h-screen flex-col items-center justify-center academic-hero-bg p-4">
      <Link href="/" className="mb-6 flex items-center gap-2.5 text-slate-900">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-600 via-violet-600 to-cyan-500 text-white shadow-md">
          <TerminalSquare className="h-5 w-5" />
        </div>
        <div>
          <span className="text-base font-bold tracking-tight block">LabCloud Studio</span>
          <span className="text-[11px] text-slate-500 block">Academic Coding &amp; DB Platform</span>
        </div>
      </Link>

      <Card className="w-full max-w-md border-indigo-100 shadow-lg">
        <CardHeader className="bg-gradient-to-r from-indigo-50/70 to-cyan-50/60">
          <CardTitle className="flex items-center justify-between">
            <span>Sign in to your account</span>
            <ShieldCheck className="h-4 w-4 text-emerald-600" />
          </CardTitle>
          <p className="text-xs text-slate-600 mt-1">
            Use your instructor or student credentials to access virtual coding &amp; PostgreSQL labs.
          </p>
        </CardHeader>
        <CardContent>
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
          <p className="mt-4 text-center text-sm text-slate-600">
            Need an account?{" "}
            <Link href="/register" className="font-semibold text-indigo-600 hover:underline">
              Create account
            </Link>
          </p>
        </CardContent>
      </Card>
    </main>
  );
}
