"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Archive,
  Code2,
  Database,
  FolderGit2,
  Play,
  Plus,
  ShieldCheck,
  Terminal,
  Trash2,
} from "lucide-react";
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
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#f4f6fb] text-sm text-slate-600">
        Loading workspace console...
      </div>
    );
  }

  const isInstructor = user.role === "instructor" || user.role === "admin";
  const dbLabsCount = labs.filter((l) => l.database_enabled).length;
  const activeCount = labs.filter((l) => l.status === "active").length;

  return (
    <AppShell
      title={isInstructor ? "Instructor Labs Console" : "Student Virtual Labs Portal"}
      subtitle={
        isInstructor
          ? "Design isolated code & PostgreSQL lab environments from database-backed fixed templates."
          : "Launch any active course lab to code, run SQL queries live, and use AI debugging."
      }
    >
      <div className="space-y-6">
        {/* Vibrant Academic Metric Strip */}
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
          <div className="rounded-xl border border-indigo-100 bg-white p-4 shadow-xs">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">Available Labs</span>
              <Terminal className="h-4 w-4 text-indigo-600" />
            </div>
            <div className="mt-2 text-2xl font-bold text-slate-900">{activeCount}</div>
          </div>

          <div className="rounded-xl border border-cyan-100 bg-white p-4 shadow-xs">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">PostgreSQL DB Labs</span>
              <Database className="h-4 w-4 text-cyan-600" />
            </div>
            <div className="mt-2 text-2xl font-bold text-cyan-700">{dbLabsCount}</div>
          </div>

          <div className="rounded-xl border border-violet-100 bg-white p-4 shadow-xs">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">My Workspaces</span>
              <FolderGit2 className="h-4 w-4 text-violet-600" />
            </div>
            <div className="mt-2 text-2xl font-bold text-violet-700">{workspaces.length}</div>
          </div>

          <div className="rounded-xl border border-emerald-100 bg-white p-4 shadow-xs">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">Sandbox Security</span>
              <ShieldCheck className="h-4 w-4 text-emerald-600" />
            </div>
            <div className="mt-2 text-sm font-semibold text-emerald-700">Strict Per-Student</div>
          </div>
        </div>

        <Card className="border-indigo-100/80">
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
              <div className="rounded-xl border border-dashed border-indigo-200 bg-indigo-50/30 p-10 text-center">
                <Code2 className="mx-auto h-9 w-9 text-indigo-400" />
                <p className="mt-2 text-sm font-semibold text-slate-800">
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
                    className="group relative flex flex-col justify-between overflow-hidden rounded-xl border border-slate-200 bg-white p-5 shadow-xs hover:border-indigo-300 hover:shadow-md transition-all"
                  >
                    <div
                      className={`absolute inset-x-0 top-0 h-1 ${
                        lab.database_enabled
                          ? "bg-gradient-to-r from-cyan-500 via-teal-500 to-indigo-500"
                          : "bg-gradient-to-r from-indigo-500 to-violet-500"
                      }`}
                    />
                    <div>
                      <div className="flex items-start justify-between gap-2 pt-1">
                        <div>
                          <span className="text-xs font-bold uppercase tracking-wider text-indigo-600">
                            {lab.course_code}
                          </span>
                          <h4 className="text-base font-bold text-slate-900">
                            {lab.course_name}
                          </h4>
                        </div>
                        <Badge variant={lab.status === "active" ? "success" : "outline"}>
                          {lab.status}
                        </Badge>
                      </div>

                      <div className="mt-3 flex flex-wrap gap-1.5">
                        <Badge variant="indigo">{lab.template_id}</Badge>
                        <Badge variant="outline">
                          {lab.language} {lab.runtime_version}
                        </Badge>
                        <Badge variant="outline">{lab.project_structure}</Badge>
                        {lab.database_enabled && (
                          <Badge variant="teal" className="gap-1">
                            <Database className="h-3 w-3" />
                            PostgreSQL 16
                          </Badge>
                        )}
                        {lab.stdin_required && <Badge variant="warning">Interactive stdin</Badge>}
                      </div>

                      <p className="mt-3 text-xs text-slate-500">
                        Entry: <code className="text-slate-700">{lab.start_file}</code> · Persistence:{" "}
                        {lab.persistent_workspace ? "Enabled" : "Ephemeral"}
                      </p>
                    </div>

                    <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3">
                      <Button
                        size="sm"
                        variant={lab.database_enabled ? "teal" : "success"}
                        onClick={() => handleLaunchLab(lab.id)}
                        disabled={launchingId === lab.id}
                        className="gap-1.5"
                      >
                        <Play className="h-3.5 w-3.5" />
                        {launchingId === lab.id
                          ? "Provisioning Sandbox..."
                          : isInstructor
                          ? "Open Sandbox IDE"
                          : "Launch Virtual Lab"}
                      </Button>

                      {isInstructor && (
                        <div className="flex items-center gap-1.5">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => handleToggleStatus(lab)}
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
                            className="text-rose-600 hover:bg-rose-50"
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
          <Card className="border-cyan-100/80">
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <FolderGit2 className="h-4 w-4 text-indigo-600" />
                My Saved Workspaces
              </CardTitle>
            </CardHeader>
            <CardContent className="divide-y divide-slate-100">
              {workspaces.map((ws) => (
                <div key={ws.id} className="flex items-center justify-between py-3.5">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-sm text-slate-900">
                        {ws.course_code}: {ws.course_name}
                      </span>
                      <Badge variant="indigo">{ws.template_id}</Badge>
                      {ws.database_enabled && (
                        <Badge variant="teal" className="gap-1">
                          <Database className="h-3 w-3" />
                          DB: {ws.db_name || "isolated"}
                        </Badge>
                      )}
                    </div>
                    <div className="text-xs text-slate-500 mt-1">
                      Entry: <code>{ws.start_file}</code> · {(ws.total_size_bytes / 1024).toFixed(1)} KB stored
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
