"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Database,
  Lock,
  ShieldCheck,
  Sparkles,
  XCircle,
} from "lucide-react";
import {
  ClarificationQuestion,
  createLab,
  extractConfig,
  getTemplates,
  LabConfigRequest,
  TemplateManifest,
  validateLabConfig,
  ValidationResult,
} from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import { ClarificationForm } from "./ClarificationForm";

const EXAMPLE_PROMPTS = [
  "Java OOP + PostgreSQL database lab for CS310 where students write JDBC and SQL queries",
  "CS201 Java 21 OOP lab with multiple classes starting at Main.java and Scanner stdin input",
  "PostgreSQL SQL lab for DB101 with courses and enrollments tables",
];

const SAMPLE_INIT_SQL = `CREATE TABLE IF NOT EXISTS students (
    id SERIAL PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL,
    major VARCHAR(60) DEFAULT 'Computer Science',
    gpa NUMERIC(3,2) DEFAULT 3.50
);

INSERT INTO students (full_name, major, gpa) VALUES
    ('Amina Al-Mansoor', 'Software Engineering', 3.90),
    ('Youssef Kareem', 'Data Science', 3.72);`;

export function LabWizard() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const { data: templates = [] } = useQuery({
    queryKey: ["templates"],
    queryFn: getTemplates,
  });

  const [config, setConfig] = useState<LabConfigRequest>({
    course_name: "",
    course_code: "",
    language: "java",
    runtime_version: "21",
    template_id: "java-postgres-v1",
    project_structure: "multi_file",
    start_file: "Main.java",
    stdin_required: true,
    persistent_workspace: true,
    dependencies: ["postgresql-jdbc"],
    network_access: false,
    database_enabled: true,
    database_engine: "postgresql",
    init_sql: "",
  });

  const [aiPrompt, setAiPrompt] = useState("");
  const [aiLoading, setAiLoading] = useState(false);
  const [providerUsed, setProviderUsed] = useState<string | null>(null);
  const [questions, setQuestions] = useState<ClarificationQuestion[]>([]);
  const [answers, setAnswers] = useState<Record<string, string | string[]>>({});
  const [fieldMap, setFieldMap] = useState<Record<string, string>>({});
  const [validation, setValidation] = useState<ValidationResult | null>(null);

  const selectedTemplate: TemplateManifest | undefined = templates.find(
    (t) => t.template_id === config.template_id
  );

  // Live backend validation whenever config fields update
  useEffect(() => {
    const timer = setTimeout(async () => {
      if (!config.course_name.trim() || !config.course_code.trim()) {
        setValidation(null);
        return;
      }
      try {
        const res = await validateLabConfig({
          ...config,
          network_access: false,
          init_sql: config.init_sql?.trim() ? config.init_sql : null,
        });
        setValidation(res);
      } catch {
        // Ignore transient validation call errors
      }
    }, 300);
    return () => clearTimeout(timer);
  }, [config]);

  const handleTemplateSelect = (templateId: string) => {
    const tpl = templates.find((t) => t.template_id === templateId);
    if (!tpl) return;
    const hasDb = tpl.database_engine === "postgresql";
    setConfig((prev) => ({
      ...prev,
      template_id: tpl.template_id,
      language: tpl.language,
      runtime_version: tpl.runtime_versions[0] || "",
      start_file: tpl.start_file_rules.default_name,
      dependencies: hasDb && tpl.allowed_dependencies.length > 0 ? [tpl.allowed_dependencies[0]] : [],
      database_enabled: hasDb,
      database_engine: tpl.database_engine,
    }));
  };

  const applyExtractedConfig = (proposed: Partial<LabConfigRequest> | null) => {
    if (!proposed) return;
    setConfig((prev) => {
      const nextTemplate =
        templates.find((t) => t.template_id === proposed.template_id) ||
        templates.find((t) => t.template_id === prev.template_id);
      const dbEnabled =
        typeof proposed.database_enabled === "boolean"
          ? proposed.database_enabled
          : nextTemplate?.database_engine === "postgresql";
      return {
        ...prev,
        ...proposed,
        language: nextTemplate?.language || proposed.language || prev.language,
        database_enabled: dbEnabled,
        database_engine: dbEnabled ? "postgresql" : null,
        network_access: false,
        dependencies: Array.isArray(proposed.dependencies) ? proposed.dependencies : prev.dependencies,
      };
    });
  };

  const handleExtractWithAI = async () => {
    if (!aiPrompt.trim()) return;
    setAiLoading(true);
    setError(null);
    try {
      const res = await extractConfig(aiPrompt);
      setProviderUsed(res.provider_used);
      setQuestions(res.clarification_questions || []);
      setAnswers({});
      const map: Record<string, string> = {};
      for (const q of res.clarification_questions || []) {
        map[q.id] = q.field;
      }
      setFieldMap(map);
      if (res.proposed_config) {
        applyExtractedConfig(res.proposed_config);
      }
      if (res.errors && res.errors.length > 0) {
        setError(res.errors.join(" "));
      }
    } catch {
      setError("AI extraction service unavailable. You can complete the fields directly below.");
    } finally {
      setAiLoading(false);
    }
  };

  const handleAnswerChange = (qId: string, field: string, val: string | string[]) => {
    setAnswers((prev) => ({ ...prev, [qId]: val }));
    setFieldMap((prev) => ({ ...prev, [qId]: field }));

    setConfig((prev) => {
      const next = { ...prev };
      if (
        (field === "stdin_required" ||
          field === "persistent_workspace" ||
          field === "database_enabled") &&
        typeof val === "string"
      ) {
        const b = val.toLowerCase() === "yes" || val.toLowerCase() === "true";
        next[field] = b;
        if (field === "database_enabled") {
          next.database_engine = b ? "postgresql" : null;
          if (b && next.template_id === "java-basic-v1") {
            next.template_id = "java-postgres-v1";
            next.dependencies = ["postgresql-jdbc"];
          } else if (b && next.template_id === "python-basic-v1") {
            next.template_id = "python-postgres-v1";
          } else if (!b && next.template_id === "java-postgres-v1") {
            next.template_id = "java-basic-v1";
            next.dependencies = [];
          }
        }
      } else if (field === "template_id" && typeof val === "string") {
        const tpl = templates.find((t) => t.template_id === val);
        if (tpl) {
          next.template_id = tpl.template_id;
          next.language = tpl.language;
          next.runtime_version = tpl.runtime_versions[0] || next.runtime_version;
          next.start_file = tpl.start_file_rules.default_name;
          next.database_enabled = tpl.database_engine === "postgresql";
          next.database_engine = tpl.database_engine;
          next.dependencies =
            tpl.database_engine && tpl.allowed_dependencies.length > 0
              ? [tpl.allowed_dependencies[0]]
              : [];
        }
      } else if (field === "runtime_version" && typeof val === "string") {
        next.runtime_version = val;
      } else if (field === "project_structure" && (val === "single_file" || val === "multi_file")) {
        next.project_structure = val;
      } else if (field === "dependencies" && Array.isArray(val)) {
        next.dependencies = val;
      } else if (
        (field === "course_code" ||
          field === "course_name" ||
          field === "start_file" ||
          field === "init_sql") &&
        typeof val === "string"
      ) {
        next[field] = val;
      }
      return next;
    });
  };

  const handleApplyAnswers = async () => {
    setAiLoading(true);
    setError(null);
    const byField: Record<string, string | string[]> = {};
    for (const [qId, val] of Object.entries(answers)) {
      const field = fieldMap[qId];
      if (field) byField[field] = val;
    }
    try {
      const res = await extractConfig(aiPrompt || "Apply clarified settings", config, byField);
      setProviderUsed(res.provider_used);
      setQuestions(res.clarification_questions || []);
      if (res.proposed_config) {
        applyExtractedConfig(res.proposed_config);
      }
    } catch {
      setError("Could not re-validate clarified answers.");
    } finally {
      setAiLoading(false);
    }
  };

  const handleConfirm = async () => {
    setSubmitting(true);
    setError(null);
    try {
      await createLab({
        ...config,
        network_access: false,
        database_engine: config.database_enabled ? "postgresql" : null,
        init_sql: config.init_sql?.trim() ? config.init_sql : null,
      });
      router.push("/dashboard");
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: { errors?: string[] } | string } } })
        ?.response?.data?.detail;
      if (typeof detail === "object" && detail?.errors) {
        setError(detail.errors.join(" "));
      } else if (typeof detail === "string") {
        setError(detail);
      } else {
        setError("Validation failed. Please check all required fields.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      {/* Left 7 columns: AI Configurator + Structured Controls */}
      <div className="space-y-6 lg:col-span-7">
        {/* AI Config Extractor Card */}
        <Card className="border-indigo-100 overflow-hidden">
          <div className="h-1 bg-gradient-to-r from-indigo-600 via-violet-600 to-cyan-500" />
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-indigo-600" />
                1. Describe Lab Environment (AI Configuration Extractor)
              </CardTitle>
              <p className="mt-1 text-xs text-slate-600">
                Describe language, PostgreSQL needs, OOP structure, and stdin. The AI analyzes
                gaps, asks friendly clarifying questions first, and selects only approved templates.
              </p>
            </div>
            {providerUsed && <Badge variant="indigo">{providerUsed}</Badge>}
          </CardHeader>
          <CardContent className="space-y-3">
            <Textarea
              placeholder="e.g. Create a Java OOP + PostgreSQL database lab for CS310 with starter student table and Scanner input..."
              value={aiPrompt}
              onChange={(e) => setAiPrompt(e.target.value)}
              rows={3}
            />
            <div className="flex flex-wrap gap-1.5">
              {EXAMPLE_PROMPTS.map((ex, i) => (
                <button
                  key={i}
                  type="button"
                  onClick={() => setAiPrompt(ex)}
                  className="rounded-lg border border-indigo-100 bg-indigo-50/50 px-2.5 py-1 text-[11px] font-medium text-indigo-700 hover:bg-indigo-100/70 transition-colors cursor-pointer"
                >
                  Preset {i + 1}: {ex.slice(0, 44)}...
                </button>
              ))}
            </div>
            <div className="flex items-center gap-3 pt-1">
              <Button
                type="button"
                variant="ai"
                onClick={handleExtractWithAI}
                disabled={aiLoading || !aiPrompt.trim()}
                className="gap-1.5"
              >
                <Sparkles className="h-3.5 w-3.5" />
                {aiLoading ? "Analyzing Lab Request..." : "Analyze & Ask Questions"}
              </Button>
              {questions.length > 0 && (
                <Button
                  type="button"
                  variant="outline"
                  onClick={handleApplyAnswers}
                  disabled={aiLoading}
                >
                  Apply Answers &amp; Fill Template
                </Button>
              )}
            </div>

            <ClarificationForm
              questions={questions}
              answers={answers}
              onAnswerChange={handleAnswerChange}
            />
          </CardContent>
        </Card>

        {/* Authoritative Configuration Form */}
        <Card className="border-indigo-100">
          <CardHeader>
            <CardTitle>2. Lab Environment Specification</CardTitle>
          </CardHeader>
          <CardContent className="space-y-5">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="course_code">Course Code</Label>
                <Input
                  id="course_code"
                  placeholder="CS310"
                  value={config.course_code}
                  onChange={(e) => setConfig({ ...config, course_code: e.target.value })}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="course_name">Course Name</Label>
                <Input
                  id="course_name"
                  placeholder="Java OOP & Database Engineering"
                  value={config.course_name}
                  onChange={(e) => setConfig({ ...config, course_name: e.target.value })}
                />
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="template_id">Database-Backed Fixed Template</Label>
                <select
                  id="template_id"
                  value={config.template_id}
                  onChange={(e) => handleTemplateSelect(e.target.value)}
                  className="flex h-9 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
                >
                  {templates.map((t) => (
                    <option key={t.template_id} value={t.template_id}>
                      {t.display_name} ({t.template_id})
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="runtime_version">Runtime Version</Label>
                <select
                  id="runtime_version"
                  value={config.runtime_version}
                  onChange={(e) => setConfig({ ...config, runtime_version: e.target.value })}
                  className="flex h-9 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
                >
                  {(selectedTemplate?.runtime_versions || [config.runtime_version]).map((v) => (
                    <option key={v} value={v}>
                      {v}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label>Project Structure</Label>
                <div className="flex gap-2.5 pt-1">
                  {(["single_file", "multi_file"] as const).map((ps) => (
                    <label
                      key={ps}
                      className={`flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-1.5 text-xs font-semibold transition-all ${
                        config.project_structure === ps
                          ? "border-indigo-600 bg-indigo-600 text-white shadow-xs"
                          : "border-slate-200 bg-white text-slate-700 hover:bg-indigo-50/40"
                      }`}
                    >
                      <input
                        type="radio"
                        name="project_structure"
                        className="sr-only"
                        checked={config.project_structure === ps}
                        onChange={() => setConfig({ ...config, project_structure: ps })}
                      />
                      {ps === "single_file" ? "Single File" : "Multi-File OOP"}
                    </label>
                  ))}
                </div>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="start_file">Entry / Start File</Label>
                <Input
                  id="start_file"
                  value={config.start_file}
                  onChange={(e) => setConfig({ ...config, start_file: e.target.value })}
                />
              </div>
            </div>

            {/* Sandbox PostgreSQL Section */}
            <div className="space-y-3 rounded-xl border border-cyan-200 bg-cyan-50/40 p-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Database className="h-4 w-4 text-cyan-700" />
                  <span className="text-sm font-semibold text-slate-900">
                    Isolated Student PostgreSQL 16 Database
                  </span>
                </div>
                <Badge variant={config.database_enabled ? "teal" : "outline"}>
                  {config.database_enabled ? "PostgreSQL Active" : "Code Only"}
                </Badge>
              </div>

              <label className="flex cursor-pointer items-center gap-2.5 text-xs font-medium text-slate-800">
                <input
                  type="checkbox"
                  checked={!!config.database_enabled}
                  disabled={!selectedTemplate?.database_engine}
                  onChange={(e) =>
                    setConfig({
                      ...config,
                      database_enabled: e.target.checked,
                      database_engine: e.target.checked ? "postgresql" : null,
                    })
                  }
                />
                {selectedTemplate?.database_engine
                  ? "Provision isolated PostgreSQL database + JDBC/SQL table viewer per student workspace"
                  : "Current template is code-only — pick 'java-postgres-v1', 'sql-postgres-v1', or 'python-postgres-v1' for PostgreSQL."}
              </label>

              {config.database_enabled && (
                <div className="space-y-1.5 pt-1">
                  <div className="flex items-center justify-between">
                    <Label htmlFor="init_sql" className="text-xs text-slate-700">
                      Starter Database Schema &amp; Seed SQL (auto-loaded per student)
                    </Label>
                    <button
                      type="button"
                      onClick={() => setConfig({ ...config, init_sql: SAMPLE_INIT_SQL })}
                      className="text-[11px] font-semibold text-cyan-700 hover:underline cursor-pointer"
                    >
                      Load Sample Student Table SQL
                    </button>
                  </div>
                  <Textarea
                    id="init_sql"
                    rows={4}
                    placeholder="CREATE TABLE IF NOT EXISTS ...;"
                    value={config.init_sql || ""}
                    onChange={(e) => setConfig({ ...config, init_sql: e.target.value })}
                    className="font-mono text-xs bg-white"
                  />
                </div>
              )}
            </div>

            <div className="grid grid-cols-1 gap-3 rounded-xl border border-slate-200 bg-slate-50/80 p-3.5 sm:grid-cols-2">
              <label className="flex cursor-pointer items-center gap-2.5 text-sm text-slate-800">
                <input
                  type="checkbox"
                  checked={config.stdin_required}
                  onChange={(e) => setConfig({ ...config, stdin_required: e.target.checked })}
                />
                Interactive Stdin (Scanner / input)
              </label>
              <label className="flex cursor-pointer items-center gap-2.5 text-sm text-slate-800">
                <input
                  type="checkbox"
                  checked={config.persistent_workspace}
                  onChange={(e) =>
                    setConfig({ ...config, persistent_workspace: e.target.checked })
                  }
                />
                Persistent Student Workspace
              </label>
              <label className="flex items-center gap-2 text-xs text-slate-500 sm:col-span-2">
                <Lock className="h-3.5 w-3.5 text-emerald-600" />
                External Internet Egress: Strictly Blocked (code-only = network none · DB = internal bridge only)
              </label>
            </div>

            <div className="space-y-2">
              <Label>Approved Dependencies ({config.template_id})</Label>
              {selectedTemplate && selectedTemplate.allowed_dependencies.length > 0 ? (
                <div className="flex flex-wrap gap-2">
                  {selectedTemplate.allowed_dependencies.map((dep) => {
                    const checked = config.dependencies.includes(dep);
                    return (
                      <label
                        key={dep}
                        className={`flex cursor-pointer items-center gap-1.5 rounded-lg border px-3 py-1 text-xs font-semibold transition-all ${
                          checked
                            ? "border-indigo-600 bg-indigo-600 text-white"
                            : "border-slate-200 bg-white text-slate-700"
                        }`}
                      >
                        <input
                          type="checkbox"
                          className="sr-only"
                          checked={checked}
                          onChange={(e) => {
                            if (e.target.checked) {
                              setConfig({ ...config, dependencies: [...config.dependencies, dep] });
                            } else {
                              setConfig({
                                ...config,
                                dependencies: config.dependencies.filter((d) => d !== dep),
                              });
                            }
                          }}
                        />
                        {dep}
                      </label>
                    );
                  })}
                </div>
              ) : (
                <p className="text-xs text-slate-500">
                  Standard library only — no external packages required.
                </p>
              )}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Right 5 columns: Authoritative Validation + Docker Security Policy + Provision */}
      <div className="space-y-6 lg:col-span-5">
        <Card className="sticky top-20 border-indigo-100">
          <CardHeader>
            <CardTitle className="flex items-center justify-between">
              <span className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-emerald-600" />
                Validation &amp; Sandbox Policy
              </span>
              {validation && (
                <Badge
                  variant={
                    validation.status === "valid"
                      ? "success"
                      : validation.status === "rejected"
                      ? "destructive"
                      : "warning"
                  }
                >
                  {validation.status}
                </Badge>
              )}
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {validation?.status === "valid" && (
              <div className="flex items-start gap-2 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800">
                <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" />
                <span>
                  Backend validation passed. All settings match approved template{" "}
                  <strong>{config.template_id}</strong>.
                </span>
              </div>
            )}

            {validation?.status === "rejected" && (
              <div className="space-y-1 rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">
                <div className="flex items-center gap-1.5 font-semibold">
                  <XCircle className="h-4 w-4" />
                  Rejected by Validation Engine
                </div>
                {validation.errors.map((errMsg, idx) => (
                  <div key={idx}>• {errMsg}</div>
                ))}
              </div>
            )}

            {validation && validation.warnings.length > 0 && (
              <div className="space-y-1 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
                <div className="flex items-center gap-1.5 font-semibold">
                  <AlertTriangle className="h-4 w-4" />
                  Policy Warnings
                </div>
                {validation.warnings.map((w, idx) => (
                  <div key={idx}>• {w}</div>
                ))}
              </div>
            )}

            {selectedTemplate && (
              <div className="rounded-lg border border-indigo-100 bg-indigo-50/40 p-3.5 text-xs space-y-1.5">
                <div className="font-semibold text-indigo-950">
                  Enforced Container &amp; DB Isolation
                </div>
                <div className="grid grid-cols-2 gap-y-1 text-slate-600">
                  <span>Image:</span>
                  <code className="text-slate-900 truncate">{selectedTemplate.docker_image}</code>
                  <span>User:</span>
                  <span className="text-slate-900">
                    non-root (uid={selectedTemplate.security_policy.run_as_uid})
                  </span>
                  <span>Network:</span>
                  <span className="text-slate-900">
                    {selectedTemplate.security_policy.allow_internal_db
                      ? "internal-db bridge (0 internet)"
                      : "none (completely offline)"}
                  </span>
                  <span>Database Policy:</span>
                  <span className="text-slate-900">
                    {config.database_enabled
                      ? "dedicated student DB + role (NOCREATEDB)"
                      : "disabled"}
                  </span>
                  <span>Filesystem:</span>
                  <span className="text-slate-900">read-only root + tmpfs /tmp</span>
                  <span>Capabilities:</span>
                  <span className="text-slate-900">cap_drop=ALL, no-new-privileges</span>
                  <span>Limits:</span>
                  <span className="text-slate-900">
                    {selectedTemplate.resource_limits.memory_mb}MB /{" "}
                    {selectedTemplate.resource_limits.pids_limit} PIDs /{" "}
                    {selectedTemplate.resource_limits.timeout_seconds}s
                  </span>
                </div>
              </div>
            )}

            <div>
              <div className="mb-1.5 text-xs font-semibold text-slate-600">
                Lab Environment Spec (JSON Preview)
              </div>
              <pre className="max-h-52 overflow-auto rounded-lg bg-[#0b1120] p-3 text-[11px] text-cyan-100">
                {JSON.stringify(
                  validation?.spec ?? {
                    course: { name: config.course_name, code: config.course_code },
                    lab: {
                      language: config.language,
                      runtime_version: config.runtime_version,
                      template_id: config.template_id,
                      project_structure: config.project_structure,
                      start_file: config.start_file,
                      stdin_required: config.stdin_required,
                      persistent_workspace: config.persistent_workspace,
                      database_enabled: config.database_enabled,
                      database_engine: config.database_engine,
                    },
                    dependencies: config.dependencies,
                    network_access: false,
                  },
                  null,
                  2
                )}
              </pre>
            </div>

            {error && (
              <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">
                {error}
              </div>
            )}

            <Button
              type="button"
              variant={config.database_enabled ? "teal" : "success"}
              size="lg"
              className="w-full"
              onClick={handleConfirm}
              disabled={submitting || validation?.status === "rejected" || !config.course_name || !config.course_code}
            >
              {submitting ? "Provisioning Virtual Lab..." : "Confirm & Provision Virtual Lab"}
            </Button>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
