"use client";

import { useQuery } from "@tanstack/react-query";
import { Shield } from "lucide-react";
import { getTemplates } from "@/lib/api";
import { AppShell } from "@/components/layout/AppShell";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";

export default function TemplatesPage() {
  const { data: templates = [], isLoading } = useQuery({
    queryKey: ["templates"],
    queryFn: getTemplates,
  });

  return (
    <AppShell
      title="Admin Template Registry"
      subtitle="Immutable execution templates approved by security policy. Instructors choose from this catalog — no dynamic Dockerfiles are ever generated."
    >
      {isLoading ? (
        <p className="text-sm text-slate-500">Loading template registry...</p>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {templates.map((tpl) => (
            <Card key={tpl.template_id}>
              <CardHeader className="flex flex-row items-center justify-between">
                <CardTitle>{tpl.display_name}</CardTitle>
                <div className="flex gap-1.5">
                  <Badge>{tpl.template_id}</Badge>
                  <Badge variant="outline">{tpl.language}</Badge>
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
                  <div>
                    <span className="font-semibold text-slate-800">Build Cmd:</span>{" "}
                    <code>{tpl.build_command || "Interpreted (none)"}</code>
                  </div>
                  <div>
                    <span className="font-semibold text-slate-800">Run Cmd:</span>{" "}
                    <code>{tpl.run_command}</code>
                  </div>
                  <div>
                    <span className="font-semibold text-slate-800">File Rules:</span>{" "}
                    max {tpl.file_rules.max_files} files ·{" "}
                    {tpl.file_rules.allowed_extensions.join(", ")}
                  </div>
                  <div>
                    <span className="font-semibold text-slate-800">Resource Limits:</span>{" "}
                    {tpl.resource_limits.memory_mb}MB RAM · {tpl.resource_limits.pids_limit} PIDs ·{" "}
                    {tpl.resource_limits.timeout_seconds}s
                  </div>
                </div>

                <div className="rounded border border-slate-200 bg-slate-50 p-2.5 flex items-start gap-2">
                  <Shield className="h-4 w-4 text-emerald-600 shrink-0 mt-0.5" />
                  <div>
                    <span className="font-semibold text-slate-800">Security Policy:</span>{" "}
                    uid={tpl.security_policy.run_as_uid}, no_network=
                    {String(tpl.security_policy.no_network)}, read_only_root=
                    {String(tpl.security_policy.read_only_root)}, no_host_mounts=
                    {String(tpl.security_policy.no_host_mounts)}, cap_drop=
                    {tpl.security_policy.drop_capabilities.join(",")}
                  </div>
                </div>

                <div>
                  <span className="font-semibold text-slate-800">Allowed Dependencies:</span>{" "}
                  {tpl.allowed_dependencies.length > 0
                    ? tpl.allowed_dependencies.join(", ")
                    : "None (standard library only)"}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </AppShell>
  );
}
