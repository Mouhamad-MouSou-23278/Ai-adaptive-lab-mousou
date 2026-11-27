"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Database, Plus, Shield, Trash2 } from "lucide-react";
import {
  createTemplate,
  deleteTemplate,
  getApprovedImages,
  getTemplates,
  TemplateCreateRequest,
} from "@/lib/api";
import { AppShell } from "@/components/layout/AppShell";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export default function TemplatesPage() {
  const queryClient = useQueryClient();
  const [showCreate, setShowCreate] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const { data: templates = [], isLoading } = useQuery({
    queryKey: ["templates"],
    queryFn: getTemplates,
  });

  const { data: approvedImages = [] } = useQuery({
    queryKey: ["approved-images"],
    queryFn: getApprovedImages,
  });

  const [form, setForm] = useState<TemplateCreateRequest>({
    template_id: "",
    language: "java",
    display_name: "",
    runtime_versions: ["21"],
    project_structures: ["single_file", "multi_file"],
    docker_image: "labcloud-java-postgres:21-v1",
    build_command:
      "javac -cp /opt/jdbc/postgresql-42.7.5.jar:/tmp/work -d /tmp/build /tmp/work/*.java",
    run_command: "java -cp /tmp/build:/opt/jdbc/postgresql-42.7.5.jar {class_name}",
    stdin_support: true,
    allowed_dependencies: ["postgresql-jdbc"],
    database_engine: "postgresql",
    allowed_extensions: [".java", ".sql", ".txt"],
    default_start_file: "Main.java",
    required_extension: ".java",
    memory_mb: 320,
    timeout_seconds: 30,
    pids_limit: 60,
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSaving(true);
    try {
      await createTemplate(form);
      await queryClient.invalidateQueries({ queryKey: ["templates"] });
      setShowCreate(false);
      setForm((p) => ({ ...p, template_id: "", display_name: "" }));
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(msg || "Failed to register database template.");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (templateId: string) => {
    await deleteTemplate(templateId);
    await queryClient.invalidateQueries({ queryKey: ["templates"] });
  };

  return (
    <AppShell
      title="Database-Backed Template Registry"
      subtitle="Audited execution templates persisted in PostgreSQL. Register new language + database combinations using strictly allowlisted base images and locked security policies."
    >
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <div className="text-xs text-slate-600">
            Showing <strong>{templates.length}</strong> security-hardened execution templates
          </div>
          <Button size="sm" onClick={() => setShowCreate((v) => !v)} className="gap-1.5">
            <Plus className="h-4 w-4" />
            {showCreate ? "Close Form" : "Register Dynamic DB Template"}
          </Button>
        </div>

        {showCreate && (
          <Card className="border-indigo-200">
            <CardHeader className="bg-indigo-50/50">
              <CardTitle>Register Dynamic Language + Database Template</CardTitle>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleCreate} className="grid grid-cols-1 gap-4 md:grid-cols-3">
                <div className="space-y-1.5">
                  <Label>Template ID (slug)</Label>
                  <Input
                    required
                    placeholder="java-postgres-oop-v2"
                    value={form.template_id}
                    onChange={(e) => setForm({ ...form, template_id: e.target.value })}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label>Display Name</Label>
                  <Input
                    required
                    placeholder="Java 21 OOP + Postgres Lab"
                    value={form.display_name}
                    onChange={(e) => setForm({ ...form, display_name: e.target.value })}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label>Language</Label>
                  <select
                    value={form.language}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        language: e.target.value as TemplateCreateRequest["language"],
                      })
                    }
                    className="flex h-9 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
                  >
                    <option value="java">Java</option>
                    <option value="sql">SQL</option>
                    <option value="python">Python</option>
                    <option value="cpp">C++</option>
                    <option value="javascript">JavaScript (Node.js)</option>
                  </select>
                </div>

                <div className="space-y-1.5">
                  <Label>Approved Base Docker Image</Label>
                  <select
                    value={form.docker_image}
                    onChange={(e) => setForm({ ...form, docker_image: e.target.value })}
                    className="flex h-9 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
                  >
                    {(approvedImages.length > 0
                      ? approvedImages
                      : ["labcloud-java-postgres:21-v1", "eclipse-temurin:21-jdk-alpine"]
                    ).map((img) => (
                      <option key={img} value={img}>
                        {img}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="space-y-1.5">
                  <Label>Sandbox Database Engine</Label>
                  <select
                    value={form.database_engine || ""}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        database_engine: e.target.value === "postgresql" ? "postgresql" : null,
                      })
                    }
                    className="flex h-9 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
                  >
                    <option value="postgresql">PostgreSQL 16 (Isolated Per Student)</option>
                    <option value="">None (Code Only)</option>
                  </select>
                </div>

                <div className="space-y-1.5">
                  <Label>Default Entry File</Label>
                  <Input
                    required
                    value={form.default_start_file}
                    onChange={(e) => setForm({ ...form, default_start_file: e.target.value })}
                  />
                </div>

                <div className="space-y-1.5 md:col-span-3">
                  <Label>Run Command</Label>
                  <Input
                    required
                    value={form.run_command}
                    onChange={(e) => setForm({ ...form, run_command: e.target.value })}
                  />
                </div>

                {error && (
                  <div className="md:col-span-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                    {error}
                  </div>
                )}

                <div className="md:col-span-3 flex justify-end gap-2">
                  <Button type="submit" disabled={saving}>
                    {saving ? "Saving Template..." : "Save Template to PostgreSQL Registry"}
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>
        )}

        {isLoading ? (
          <p className="text-sm text-slate-500">Loading template registry...</p>
        ) : (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {templates.map((tpl) => (
              <Card key={tpl.template_id} className="overflow-hidden border-indigo-100/80">
                <div
                  className={`h-1 ${
                    tpl.database_engine
                      ? "bg-gradient-to-r from-cyan-500 to-indigo-500"
                      : "bg-gradient-to-r from-indigo-500 to-violet-500"
                  }`}
                />
                <CardHeader className="flex flex-row items-center justify-between">
                  <CardTitle>{tpl.display_name}</CardTitle>
                  <div className="flex flex-wrap gap-1.5">
                    <Badge variant="indigo">{tpl.template_id}</Badge>
                    <Badge variant="outline">{tpl.language}</Badge>
                    {tpl.database_engine && (
                      <Badge variant="teal" className="gap-1">
                        <Database className="h-3 w-3" />
                        {tpl.database_engine}
                      </Badge>
                    )}
                  </div>
                </CardHeader>
                <CardContent className="space-y-3 text-xs text-slate-600">
                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <span className="font-semibold text-slate-800">Docker Image:</span>{" "}
                      <code>{tpl.docker_image}</code>
                    </div>
                    <div>
                      <span className="font-semibold text-slate-800">Runtimes:</span>{" "}
                      {tpl.runtime_versions.join(", ")}
                    </div>
                    <div className="col-span-2">
                      <span className="font-semibold text-slate-800">Build Cmd:</span>{" "}
                      <code>{tpl.build_command || "Interpreted / Direct SQL"}</code>
                    </div>
                    <div className="col-span-2">
                      <span className="font-semibold text-slate-800">Run Cmd:</span>{" "}
                      <code>{tpl.run_command}</code>
                    </div>
                    <div>
                      <span className="font-semibold text-slate-800">File Rules:</span>{" "}
                      max {tpl.file_rules.max_files} files ·{" "}
                      {tpl.file_rules.allowed_extensions.join(", ")}
                    </div>
                    <div>
                      <span className="font-semibold text-slate-800">Limits:</span>{" "}
                      {tpl.resource_limits.memory_mb}MB RAM · {tpl.resource_limits.pids_limit} PIDs ·{" "}
                      {tpl.resource_limits.timeout_seconds}s
                    </div>
                  </div>

                  <div className="rounded-lg border border-emerald-200 bg-emerald-50/50 p-2.5 flex items-start gap-2">
                    <Shield className="h-4 w-4 text-emerald-600 shrink-0 mt-0.5" />
                    <div className="text-slate-700">
                      <span className="font-semibold text-emerald-900">Security Policy:</span>{" "}
                      uid={tpl.security_policy.run_as_uid}, no_internet=
                      {String(tpl.security_policy.no_network)}, internal_db=
                      {String(tpl.security_policy.allow_internal_db)}, read_only_root=
                      {String(tpl.security_policy.read_only_root)}, cap_drop=
                      {tpl.security_policy.drop_capabilities.join(",")}
                    </div>
                  </div>

                  <div className="flex items-center justify-between">
                    <div>
                      <span className="font-semibold text-slate-800">Dependencies:</span>{" "}
                      {tpl.allowed_dependencies.length > 0
                        ? tpl.allowed_dependencies.join(", ")
                        : "None"}
                    </div>
                    {!tpl.is_builtin && (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => handleDelete(tpl.template_id)}
                        className="text-rose-600 hover:bg-rose-50 gap-1"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        Remove
                      </Button>
                    )}
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
