"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, Code2, FolderGit2, Play, Plus, Trash2 } from "lucide-react";
import { createWorkspace, deleteLab, getLabs, getWorkspaces, LabOut, updateLab } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { AppShell } from "@/components/layout/AppShell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";

export default function DashboardPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { user, loading } = useAuthStore();
  const [launchingId, setLaunchingId] = useState<string | null>(null);

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    }
  }, [loading, user, router]);

  const { data: labs = [], isLoading: labsLoading } = useQuery({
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
    setLaunchingId(labId);
    try {
      const ws = await createWorkspace(labId);
      router.push(`/workspace/${ws.id}`);
    } finally {
      setLaunchingId(null);
    }
  };

  const handleToggleStatus = async (lab: LabOut) => {
    const nextStatus = lab.status === "active" ? "archived" : "active";
    await updateLab(lab.id, { status: nextStatus });
    await queryClient.invalidateQueries({ queryKey: ["labs"] });
  };

  const handleDeleteLab = async (labId: string) => {
    await deleteLab(labId);
    await queryClient.invalidateQueries({ queryKey: ["labs"] });
  };

  if (loading || !user) {
    return <div className="p-8 text-sm text-slate-500">Loading workspace console...</div>;
  }

  const isInstructor = user.role === "instructor" || user.role === "admin";

  return (
    <AppShell
      title={isInstructor ? "Instructor Labs Console" : "Student Virtual Labs Portal"}
      subtitle={
        isInstructor
          ? "Configure isolated lab environments from fixed security-hardened templates."
          : "Select an active course lab to launch your isolated coding sandbox."
      }
    >
      <div className="space-y-6">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>{isInstructor ? "Provisioned Labs" : "Available Virtual Labs"}</CardTitle>
            {isInstructor && (
              <Link href="/instructor/lab-setup">
                <Button size="sm" className="gap-1.5">
                  <Plus className="h-4 w-4" />
                  New Lab Wizard
                </Button>
              </Link>
            )}
          </CardHeader>
          <CardContent>
            {labsLoading ? (
              <p className="text-sm text-slate-500">Loading labs...</p>
            ) : labs.length === 0 ? (
              <div className="rounded-lg border border-dashed border-slate-300 p-8 text-center">
                <Code2 className="mx-auto h-8 w-8 text-slate-400" />
                <p className="mt-2 text-sm font-medium text-slate-700">
                  {isInstructor
                    ? "No virtual labs provisioned yet."
                    : "No active virtual labs available yet."}
                </p>
                {isInstructor && (
                  <Link href="/instructor/lab-setup">
                    <Button size="sm" className="mt-4">
                      Launch Lab Setup Wizard
                    </Button>
                  </Link>
                )}
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {labs.map((lab) => (
                  <div
                    key={lab.id}
                    className="flex flex-col justify-between rounded-lg border border-slate-200 bg-white p-4 shadow-sm"
                  >
                    <div>
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                            {lab.course_code}
                          </span>
                          <h4 className="text-base font-semibold text-slate-900">
                            {lab.course_name}
                          </h4>
                        </div>
                        <Badge variant={lab.status === "active" ? "success" : "outline"}>
                          {lab.status}
                        </Badge>
                      </div>

                      <div className="mt-3 flex flex-wrap gap-1.5">
                        <Badge variant="outline">{lab.template_id}</Badge>
                        <Badge variant="outline">
                          {lab.language} {lab.runtime_version}
                        </Badge>
                        <Badge variant="outline">{lab.project_structure}</Badge>
                        {lab.stdin_required && <Badge variant="warning">Interactive stdin</Badge>}
                      </div>

                      <p className="mt-2.5 text-xs text-slate-500">
                        Entry file: <code>{lab.start_file}</code> · Persistence:{" "}
                        {lab.persistent_workspace ? "Enabled" : "Ephemeral"}
                      </p>
                    </div>

                    <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3">
                      <Button
                        size="sm"
                        variant="success"
                        onClick={() => handleLaunchLab(lab.id)}
                        disabled={launchingId === lab.id}
                        className="gap-1.5"
                      >
                        <Play className="h-3.5 w-3.5" />
                        {launchingId === lab.id ? "Starting..." : isInstructor ? "Test IDE" : "Launch Virtual Lab"}
                      </Button>

                      {isInstructor && (
                        <div className="flex items-center gap-1.5">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => handleToggleStatus(lab)}
                            title={lab.status === "active" ? "Archive lab" : "Activate lab"}
                            className="gap-1"
                          >
                            <Archive className="h-3.5 w-3.5" />
                            {lab.status === "active" ? "Archive" : "Activate"}
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => handleDeleteLab(lab.id)}
                            title="Delete lab"
                            className="text-red-600 hover:bg-red-50"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </Button>
                        </div>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        {workspaces.length > 0 && (
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <FolderGit2 className="h-4 w-4 text-slate-700" />
                My Saved Workspaces
              </CardTitle>
            </CardHeader>
            <CardContent className="divide-y divide-slate-100">
              {workspaces.map((ws) => (
                <div key={ws.id} className="flex items-center justify-between py-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-medium text-sm text-slate-900">
                        {ws.course_code}: {ws.course_name}
                      </span>
                      <Badge variant="outline">{ws.template_id}</Badge>
                    </div>
                    <div className="text-xs text-slate-500 mt-0.5">
                      Entry: {ws.start_file} · {(ws.total_size_bytes / 1024).toFixed(1)} KB stored
                    </div>
                  </div>
                  <Link href={`/workspace/${ws.id}`}>
                    <Button variant="outline" size="sm">
                      Resume IDE
                    </Button>
                  </Link>
                </div>
              ))}
            </CardContent>
          </Card>
        )}
      </div>
    </AppShell>
  );
}
