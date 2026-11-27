"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  ClarificationQuestion,
  createLab,
  extractConfig,
  getTemplates,
  LabConfigRequest,
  TemplateManifest,
} from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { ClarificationForm } from "./ClarificationForm";

const STEPS = [
  "Basic Info",
  "Language & Template",
  "Configuration",
  "Dependencies",
  "AI Clarification",
  "Review & Confirm",
];

export function LabWizard() {
  const router = useRouter();
  const [step, setStep] = useState(0);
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
    template_id: "java-basic-v1",
    project_structure: "single_file",
    start_file: "Main.java",
    stdin_required: false,
    persistent_workspace: true,
    dependencies: [],
    network_access: false,
  });

  const [aiPrompt, setAiPrompt] = useState("");
  const [aiLoading, setAiLoading] = useState(false);
  const [questions, setQuestions] = useState<ClarificationQuestion[]>([]);
  const [answers, setAnswers] = useState<Record<string, string | string[]>>({});

  const selectedTemplate: TemplateManifest | undefined = templates.find(
    (t) => t.template_id === config.template_id
  );

  const handleTemplateSelect = (templateId: string) => {
    const tpl = templates.find((t) => t.template_id === templateId);
    if (!tpl) return;
    setConfig((prev) => ({
      ...prev,
      template_id: tpl.template_id,
      language: tpl.language,
      runtime_version: tpl.runtime_versions[0] || "",
      start_file: tpl.start_file_rules.default_name,
      dependencies: [],
    }));
  };

  const handleAskAI = async () => {
    if (!aiPrompt.trim()) return;
    setAiLoading(true);
    setError(null);
    try {
      const res = await extractConfig(aiPrompt);
      setQuestions(res.clarification_questions || []);
      if (res.proposed_config) {
        setConfig((prev) => ({
          ...prev,
          ...res.proposed_config,
          network_access: false,
        }));
      }
    } catch {
      setError("AI extraction failed or is unavailable. You can proceed with manual configuration.");
    } finally {
      setAiLoading(false);
    }
  };

  const handleConfirm = async () => {
    setSubmitting(true);
    setError(null);
    try {
      await createLab({ ...config, network_access: false });
      router.push("/dashboard");
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: { errors?: string[] } | string } } })
        ?.response?.data?.detail;
      if (typeof detail === "object" && detail?.errors) {
        setError(detail.errors.join(" "));
      } else if (typeof detail === "string") {
        setError(detail);
      } else {
        setError("Validation failed. Please review your lab configuration.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      {/* Stepper */}
      <div className="flex flex-wrap gap-2">
        {STEPS.map((label, idx) => (
          <button
            key={label}
            type="button"
            onClick={() => setStep(idx)}
            className={`rounded-full px-3 py-1 text-xs font-medium ${
              idx === step
                ? "bg-slate-900 text-white"
                : idx < step
                ? "bg-emerald-100 text-emerald-800"
                : "bg-slate-200 text-slate-600"
            }`}
          >
            {idx + 1}. {label}
          </button>
        ))}
      </div>

      <Card>
        <CardHeader>
          <CardTitle>{STEPS[step]}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {step === 0 && (
            <>
              <div className="space-y-1.5">
                <Label htmlFor="course_name">Course Name</Label>
                <Input
                  id="course_name"
                  placeholder="e.g. Object-Oriented Programming in Java"
                  value={config.course_name}
                  onChange={(e) => setConfig({ ...config, course_name: e.target.value })}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="course_code">Course Code</Label>
                <Input
                  id="course_code"
                  placeholder="e.g. CS201"
                  value={config.course_code}
                  onChange={(e) => setConfig({ ...config, course_code: e.target.value })}
                />
              </div>
            </>
          )}

          {step === 1 && (
            <>
              <div className="space-y-1.5">
                <Label htmlFor="template_id">Fixed Execution Template</Label>
                <select
                  id="template_id"
                  value={config.template_id}
                  onChange={(e) => handleTemplateSelect(e.target.value)}
                  className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-3 text-sm"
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
                  className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-3 text-sm"
                >
                  {(selectedTemplate?.runtime_versions || [config.runtime_version]).map((v) => (
                    <option key={v} value={v}>
                      {v}
                    </option>
                  ))}
                </select>
              </div>
            </>
          )}

          {step === 2 && (
            <>
              <div className="space-y-1.5">
                <Label>Project Structure</Label>
                <div className="flex gap-4">
                  {(["single_file", "multi_file"] as const).map((ps) => (
                    <label key={ps} className="flex items-center gap-2 text-sm">
                      <input
                        type="radio"
                        name="project_structure"
                        checked={config.project_structure === ps}
                        onChange={() => setConfig({ ...config, project_structure: ps })}
                      />
                      {ps === "single_file" ? "Single File" : "Multi File"}
                    </label>
                  ))}
                </div>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="start_file">Start File</Label>
                <Input
                  id="start_file"
                  value={config.start_file}
                  onChange={(e) => setConfig({ ...config, start_file: e.target.value })}
                />
              </div>
              <div className="space-y-2 pt-2">
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={config.stdin_required}
                    onChange={(e) => setConfig({ ...config, stdin_required: e.target.checked })}
                  />
                  Interactive Stdin Required (e.g. Java Scanner)
                </label>
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={config.persistent_workspace}
                    onChange={(e) =>
                      setConfig({ ...config, persistent_workspace: e.target.checked })
                    }
                  />
                  Persistent Student Workspace Files
                </label>
                <label className="flex items-center gap-2 text-sm text-slate-500">
                  <input type="checkbox" checked={false} disabled />
                  Network Access (disabled by security policy)
                </label>
              </div>
            </>
          )}

          {step === 3 && (
            <div className="space-y-2">
              <Label>Approved Dependencies for {config.template_id}</Label>
              {selectedTemplate && selectedTemplate.allowed_dependencies.length > 0 ? (
                <div className="grid grid-cols-2 gap-2 pt-1">
                  {selectedTemplate.allowed_dependencies.map((dep) => (
                    <label key={dep} className="flex items-center gap-2 text-sm">
                      <input
                        type="checkbox"
                        checked={config.dependencies.includes(dep)}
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
                  ))}
                </div>
              ) : (
                <p className="text-sm text-slate-500">
                  No external dependencies are enabled for this template.
                </p>
              )}
            </div>
          )}

          {step === 4 && (
            <div className="space-y-4">
              <div className="space-y-1.5">
                <Label htmlFor="ai_prompt">
                  Optional: Describe your lab environment (language, stdin, files)
                </Label>
                <Textarea
                  id="ai_prompt"
                  placeholder="e.g. Java 21 OOP lab with Main.java and Scanner input..."
                  value={aiPrompt}
                  onChange={(e) => setAiPrompt(e.target.value)}
                />
              </div>
              <Button type="button" variant="outline" onClick={handleAskAI} disabled={aiLoading}>
                {aiLoading ? "Extracting..." : "Ask AI to Review Config"}
              </Button>
              <ClarificationForm
                questions={questions}
                answers={answers}
                onAnswerChange={(id, val) => setAnswers({ ...answers, [id]: val })}
              />
            </div>
          )}

          {step === 5 && (
            <div className="space-y-3">
              <p className="text-sm text-slate-600">
                Review the validated Lab Environment Specification before provisioning:
              </p>
              <pre className="overflow-auto rounded-md bg-slate-950 p-4 text-xs text-slate-100">
                {JSON.stringify(config, null, 2)}
              </pre>
            </div>
          )}

          {error && (
            <div className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">
              {error}
            </div>
          )}

          <div className="flex justify-between pt-4">
            <Button
              type="button"
              variant="outline"
              disabled={step === 0}
              onClick={() => setStep((s) => Math.max(0, s - 1))}
            >
              Back
            </Button>
            {step < STEPS.length - 1 ? (
              <Button type="button" onClick={() => setStep((s) => s + 1)}>
                Next
              </Button>
            ) : (
              <Button type="button" variant="success" onClick={handleConfirm} disabled={submitting}>
                {submitting ? "Provisioning..." : "Confirm & Provision Lab"}
              </Button>
            )}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
