"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { getTemplates } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";

export default function TemplatesPage() {
  const { data: templates = [], isLoading } = useQuery({
    queryKey: ["templates"],
    queryFn: getTemplates,
  });

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white px-6 py-4 flex items-center justify-between">
        <h1 className="text-lg font-semibold text-slate-900">Admin Template Registry</h1>
        <Link href="/dashboard">
          <Button variant="outline" size="sm">
            Back to Dashboard
          </Button>
        </Link>
      </header>

      <main className="mx-auto max-w-5xl p-6 space-y-4">
        {isLoading ? (
          <p className="text-sm text-slate-500">Loading templates...</p>
        ) : (
          templates.map((tpl) => (
            <Card key={tpl.template_id}>
              <CardHeader className="flex flex-row items-center justify-between">
                <CardTitle>{tpl.display_name}</CardTitle>
                <div className="flex gap-2">
                  <Badge>{tpl.template_id}</Badge>
                  <Badge variant="outline">{tpl.language}</Badge>
                </div>
              </CardHeader>
              <CardContent className="grid grid-cols-2 gap-4 text-sm text-slate-600">
                <div>
                  <span className="font-medium text-slate-800">Docker Image:</span>{" "}
                  <code>{tpl.docker_image}</code>
                </div>
                <div>
                  <span className="font-medium text-slate-800">Runtime Versions:</span>{" "}
                  {tpl.runtime_versions.join(", ")}
                </div>
                <div>
                  <span className="font-medium text-slate-800">Limits:</span>{" "}
                  {tpl.resource_limits.memory_mb}MB RAM · {tpl.resource_limits.timeout_seconds}s
                  timeout · {tpl.resource_limits.pids_limit} PIDs
                </div>
                <div>
                  <span className="font-medium text-slate-800">Security:</span>{" "}
                  no-network={String(tpl.security_policy.no_network)}, read-only=
                  {String(tpl.security_policy.read_only_root)}
                </div>
                <div className="col-span-2">
                  <span className="font-medium text-slate-800">Allowed Dependencies:</span>{" "}
                  {tpl.allowed_dependencies.length > 0
                    ? tpl.allowed_dependencies.join(", ")
                    : "None"}
                </div>
              </CardContent>
            </Card>
          ))
        )}
      </main>
    </div>
  );
}
