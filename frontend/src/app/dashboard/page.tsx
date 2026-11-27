"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { createWorkspace, getLabs, getWorkspaces } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";

export default function DashboardPage() {
  const router = useRouter();
  const { user, loading, logout } = useAuthStore();

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    }
  }, [loading, user, router]);

  const { data: labs = [] } = useQuery({
    queryKey: ["labs"],
    queryFn: getLabs,
    enabled: !!user,
  });

  const { data: workspaces = [] } = useQuery({
    queryKey: ["workspaces"],
    queryFn: getWorkspaces,
    enabled: !!user,
  });

  const handleLaunchLab = async (labId: string) => {
    const ws = await createWorkspace(labId);
    router.push(`/workspace/${ws.id}`);
  };

  if (loading || !user) {
    return <div className="p-8 text-sm text-slate-500">Loading...</div>;
  }

  const isInstructor = user.role === "instructor" || user.role === "admin";

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white px-6 py-4 flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold text-slate-900">AI Lab Cloud Workspace</h1>
          <p className="text-xs text-slate-500">
            Signed in as {user.full_name} ({user.role})
          </p>
        </div>
        <div className="flex items-center gap-3">
          {isInstructor && (
            <>
              <Link href="/instructor/templates">
                <Button variant="outline" size="sm">
                  Template Registry
                </Button>
              </Link>
              <Link href="/instructor/lab-setup">
                <Button size="sm">+ New Lab</Button>
              </Link>
            </>
          )}
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              logout();
              router.push("/login");
            }}
          >
            Sign Out
          </Button>
        </div>
      </header>

      <main className="mx-auto max-w-5xl p-6 space-y-6">
        <Card>
          <CardHeader>
            <CardTitle>{isInstructor ? "Your Labs" : "Available Labs"}</CardTitle>
          </CardHeader>
          <CardContent>
            {labs.length === 0 ? (
              <p className="text-sm text-slate-500">
                {isInstructor
                  ? "No labs created yet. Click '+ New Lab' to configure one."
                  : "No active labs available yet."}
              </p>
            ) : (
              <div className="divide-y divide-slate-100">
                {labs.map((lab) => (
                  <div key={lab.id} className="flex items-center justify-between py-3">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-medium text-slate-900">
                          {lab.course_code}: {lab.course_name}
                        </span>
                        <Badge variant="outline">{lab.template_id}</Badge>
                        <Badge variant={lab.status === "active" ? "success" : "outline"}>
                          {lab.status}
                        </Badge>
                      </div>
                      <p className="text-xs text-slate-500 mt-0.5">
                        Language: {lab.language} {lab.runtime_version} · Start: {lab.start_file} ·
                        Stdin: {lab.stdin_required ? "Yes" : "No"}
                      </p>
                    </div>
                    <Button size="sm" onClick={() => handleLaunchLab(lab.id)}>
                      Open Workspace
                    </Button>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        {workspaces.length > 0 && (
          <Card>
            <CardHeader>
              <CardTitle>Recent Workspaces</CardTitle>
            </CardHeader>
            <CardContent className="divide-y divide-slate-100">
              {workspaces.map((ws) => (
                <div key={ws.id} className="flex items-center justify-between py-3">
                  <div>
                    <div className="font-medium text-sm text-slate-900">
                      Workspace {ws.id.slice(0, 8)} ({ws.template_id})
                    </div>
                    <div className="text-xs text-slate-500">
                      Start file: {ws.start_file} · {ws.total_size_bytes} bytes
                    </div>
                  </div>
                  <Link href={`/workspace/${ws.id}`}>
                    <Button variant="outline" size="sm">
                      Resume
                    </Button>
                  </Link>
                </div>
              ))}
            </CardContent>
          </Card>
        )}
      </main>
    </div>
  );
}
