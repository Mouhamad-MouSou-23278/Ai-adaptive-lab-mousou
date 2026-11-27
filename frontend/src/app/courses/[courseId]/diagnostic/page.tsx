"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CheckCircle2, ClipboardCheck, ShieldCheck, XCircle } from "lucide-react";
import {
  DiagnosticSubmitResult,
  getCourseDiagnostic,
  submitAssessment,
} from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { AppShell } from "@/components/layout/AppShell";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";

const ITEM_TYPE_LABELS: Record<string, string> = {
  multiple_choice: "Multiple Choice",
  code_tracing: "Code Tracing",
  error_identification: "Error Identification",
  code_completion: "Code Completion",
  practical_task: "Practical Coding / SQL Task",
};

export default function DiagnosticPage() {
  const { courseId } = useParams<{ courseId: string }>();
  const router = useRouter();
  const queryClient = useQueryClient();
  const { user, loading } = useAuthStore();

  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [result, setResult] = useState<DiagnosticSubmitResult | null>(null);

  useEffect(() => {
    if (!loading && !user) router.replace("/login");
  }, [loading, user, router]);

  const { data: assessment, isLoading } = useQuery({
    queryKey: ["diagnostic", courseId],
    queryFn: () => getCourseDiagnostic(courseId),
    enabled: !!user && !!courseId,
  });

  const submitMut = useMutation({
    mutationFn: () => {
      if (!assessment) throw new Error("Missing assessment");
      const payload = assessment.items.map((it) => ({
        item_id: it.id,
        response: answers[it.id] || "",
      }));
      return submitAssessment(assessment.id, payload);
    },
    onSuccess: async (res) => {
      setResult(res);
      await queryClient.invalidateQueries({ queryKey: ["course-state", courseId] });
      await queryClient.invalidateQueries({ queryKey: ["adaptive-rec", courseId] });
    },
  });

  if (loading || !user || isLoading || !assessment) {
    return (
      <div className="flex min-h-screen items-center justify-center themed-canvas text-sm text-slate-500">
        Loading Diagnostic Assessment...
      </div>
    );
  }

  return (
    <AppShell
      title={assessment.title}
      subtitle="Calibrates your initial Bayesian Knowledge Tracing mastery states deterministically (zero LLM grading)."
    >
      <div className="space-y-6 max-w-4xl mx-auto">
        <div className="flex items-center justify-between">
          <Link href={`/courses/${courseId}`}>
            <Button variant="outline" size="sm" className="gap-1.5">
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to Course Overview
            </Button>
          </Link>
          <Badge variant="success" className="gap-1">
            <ShieldCheck className="h-3.5 w-3.5" />
            Deterministic Grader · 5 Formats
          </Badge>
        </div>

        {result ? (
          <Card className="border-indigo-200">
            <CardHeader>
              <CardTitle className="flex items-center justify-between">
                <span>Diagnostic Calibration Complete</span>
                <Badge variant={result.total_score >= 0.7 ? "success" : "warning"}>
                  Score: {Math.round(result.total_score * 100)}% ({result.correct_count}/
                  {result.total_items})
                </Badge>
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-5">
              <div className="rounded-xl border border-indigo-200 bg-indigo-50/40 p-4 space-y-1">
                <div className="text-xs font-bold text-indigo-800 uppercase">
                  Adaptive Recommendation ({result.recommendation.action})
                </div>
                <p className="text-sm text-slate-900">{result.recommendation.explanation}</p>
              </div>

              <div className="space-y-2.5">
                {result.item_feedback.map((fb, idx) => (
                  <div
                    key={fb.item_id}
                    className={`rounded-lg border p-3.5 text-xs space-y-1 ${
                      fb.is_correct
                        ? "border-emerald-200 bg-emerald-50/40"
                        : "border-rose-200 bg-rose-50/40"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-semibold flex items-center gap-1.5">
                        {fb.is_correct ? (
                          <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                        ) : (
                          <XCircle className="h-4 w-4 text-rose-600" />
                        )}
                        Item {idx + 1} · {ITEM_TYPE_LABELS[fb.item_type] || fb.item_type}
                      </span>
                      <Badge variant="outline">KCs: {fb.kc_keys.join(", ")}</Badge>
                    </div>
                    <p className="text-slate-700">{fb.explanation}</p>
                  </div>
                ))}
              </div>

              <div className="flex justify-end gap-2">
                <Button variant="outline" onClick={() => setResult(null)}>
                  Retake Diagnostic
                </Button>
                <Link href={`/courses/${courseId}`}>
                  <Button>View Updated BKT Mastery Map</Button>
                </Link>
              </div>
            </CardContent>
          </Card>
        ) : (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              submitMut.mutate();
            }}
            className="space-y-5"
          >
            {assessment.items.map((item, idx) => (
              <Card key={item.id} className="border-indigo-100/80">
                <CardHeader className="pb-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-bold text-indigo-700">
                      Question {idx + 1} of {assessment.items.length} ·{" "}
                      {ITEM_TYPE_LABELS[item.item_type] || item.item_type}
                    </span>
                    <div className="flex items-center gap-1.5">
                      <Badge variant="outline">Difficulty {item.difficulty}/5</Badge>
                      <Badge variant="indigo">{item.kc_keys.join(", ")}</Badge>
                    </div>
                  </div>
                </CardHeader>
                <CardContent className="space-y-3">
                  <p className="text-sm font-medium text-slate-900">{item.prompt}</p>

                  {item.code_snippet && (
                    <pre className="overflow-x-auto rounded-lg bg-slate-950 p-3.5 font-mono text-xs text-slate-100">
                      {item.code_snippet}
                    </pre>
                  )}

                  {item.item_type === "multiple_choice" && item.options.length > 0 ? (
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      {item.options.map((opt) => {
                        const selected = answers[item.id] === opt;
                        return (
                          <label
                            key={opt}
                            className={`flex items-center gap-2 rounded-lg border px-3 py-2 text-xs cursor-pointer transition-colors ${
                              selected
                                ? "border-indigo-600 bg-indigo-50 text-indigo-900 font-semibold"
                                : "border-slate-200 bg-white hover:border-indigo-300"
                            }`}
                          >
                            <input
                              type="radio"
                              name={`item-${item.id}`}
                              value={opt}
                              checked={selected}
                              onChange={() =>
                                setAnswers((prev) => ({ ...prev, [item.id]: opt }))
                              }
                            />
                            <span className="font-mono">{opt}</span>
                          </label>
                        );
                      })}
                    </div>
                  ) : item.item_type === "practical_task" ? (
                    <Textarea
                      rows={4}
                      value={answers[item.id] || ""}
                      onChange={(e) =>
                        setAnswers((prev) => ({ ...prev, [item.id]: e.target.value }))
                      }
                      placeholder="Write your Java / JDBC / SQL code solution here..."
                      className="font-mono text-xs"
                    />
                  ) : (
                    <Input
                      value={answers[item.id] || ""}
                      onChange={(e) =>
                        setAnswers((prev) => ({ ...prev, [item.id]: e.target.value }))
                      }
                      placeholder={
                        item.item_type === "code_tracing"
                          ? "Enter exact output..."
                          : item.item_type === "error_identification"
                          ? "Specify line number & bug (e.g. Line 3 missing semicolon)"
                          : "Enter the missing code tokens..."
                      }
                      className="font-mono text-xs"
                    />
                  )}
                </CardContent>
              </Card>
            ))}

            <div className="flex justify-end">
              <Button type="submit" size="lg" disabled={submitMut.isPending} className="gap-2">
                <ClipboardCheck className="h-4 w-4" />
                {submitMut.isPending ? "Grading & Running BKT..." : "Submit Diagnostic"}
              </Button>
            </div>
          </form>
        )}
      </div>
    </AppShell>
  );
}
