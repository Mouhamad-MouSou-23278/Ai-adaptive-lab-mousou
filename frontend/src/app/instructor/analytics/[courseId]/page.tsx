"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  Award,
  CheckCircle2,
  Cpu,
  ShieldAlert,
  Sliders,
  Users,
} from "lucide-react";
import {
  applyTeacherOverride,
  getAdaptiveBenchmark,
  getInstructorDashboard,
  getLlmHealth,
  verifyLiveLlm,
  VerifyLLMResult,
} from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { AppShell } from "@/components/layout/AppShell";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export default function InstructorCourseDashboardPage() {
  const { courseId } = useParams<{ courseId: string }>();
  const router = useRouter();
  const queryClient = useQueryClient();
  const { user, loading } = useAuthStore();

  const [ovStudentId, setOvStudentId] = useState("");
  const [ovKcId, setOvKcId] = useState("");
  const [ovAction, setOvAction] = useState("remediate");
  const [ovMastery, setOvMastery] = useState("needs_support");
  const [ovReason, setOvReason] = useState("Instructor guided review before continuing.");
  const [ovLocked, setOvLocked] = useState(false);
  const [ovReassess, setOvReassess] = useState(false);
  const [ovBanner, setOvBanner] = useState(false);
  const [verifyPrompt, setVerifyPrompt] = useState("What is banana purple seven in Java programming?");
  const [verifyResult, setVerifyResult] = useState<VerifyLLMResult | null>(null);
  const [verifyingLlm, setVerifyingLlm] = useState(false);

  useEffect(() => {
    if (!loading && !user) router.replace("/login");
    if (!loading && user && user.role === "student") router.replace("/courses");
  }, [loading, user, router]);

  const { data: dash, isLoading } = useQuery({
    queryKey: ["instructor-dash", courseId],
    queryFn: () => getInstructorDashboard(courseId),
    enabled: !!user && !!courseId && user.role !== "student",
  });

  const { data: llmHealth } = useQuery({
    queryKey: ["llm-health"],
    queryFn: getLlmHealth,
    enabled: !!user && user.role !== "student",
  });

  const { data: benchmark, refetch: refetchBenchmark } = useQuery({
    queryKey: ["adaptive-benchmark", courseId],
    queryFn: () => getAdaptiveBenchmark(courseId),
    enabled: !!user && !!courseId && user.role !== "student",
  });

  const handleRunVerifyTest = async () => {
    setVerifyingLlm(true);
    try {
      const res = await verifyLiveLlm(verifyPrompt);
      setVerifyResult(res);
      await refetchBenchmark();
    } finally {
      setVerifyingLlm(false);
    }
  };

  const overrideMut = useMutation({
    mutationFn: () => {
      const stu = ovStudentId || dash?.student_progress[0]?.student_id || "";
      const kc = ovKcId || dash?.student_progress[0]?.kc_states[0]?.kc_id || "";
      return applyTeacherOverride(courseId, {
        student_id: stu,
        kc_id: kc,
        forced_action: ovAction,
        forced_mastery_status: ovMastery,
        locked: ovLocked,
        reason: ovReason,
        require_reassessment: ovReassess,
      });
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["instructor-dash", courseId] });
      setOvBanner(true);
      setTimeout(() => setOvBanner(false), 3000);
    },
  });

  if (loading || !user || isLoading || !dash) {
    return (
      <div className="flex min-h-screen items-center justify-center themed-canvas text-sm text-slate-500">
        Loading Instructor Analytics Dashboard...
      </div>
    );
  }

  return (
    <AppShell
      title={`${dash.course_code}: Cohort Analytics & Teacher Controls`}
      subtitle={dash.course_title}
    >
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Link href="/instructor/analytics">
            <Button variant="outline" size="sm" className="gap-1.5">
              <ArrowLeft className="h-3.5 w-3.5" />
              All Course Dashboards
            </Button>
          </Link>
          <Link href={`/courses/${courseId}`}>
            <Button variant="outline" size="sm">
              Open Course Blueprint &amp; Lessons
            </Button>
          </Link>
        </div>

        {/* Summary Metric Cards */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div className="rounded-xl border border-indigo-100 bg-white p-4 shadow-xs">
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>Tracked Students</span>
              <Users className="h-4 w-4 text-indigo-600" />
            </div>
            <div className="mt-2 text-2xl font-bold text-slate-900">
              {dash.total_students_tracked}
            </div>
          </div>

          <div className="rounded-xl border border-cyan-100 bg-white p-4 shadow-xs">
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>xAPI Learning Events</span>
              <Activity className="h-4 w-4 text-cyan-600" />
            </div>
            <div className="mt-2 text-2xl font-bold text-cyan-700">
              {dash.total_learning_events}
            </div>
          </div>

          <div className="rounded-xl border border-violet-100 bg-white p-4 shadow-xs">
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>Error Categories Captured</span>
              <ShieldAlert className="h-4 w-4 text-violet-600" />
            </div>
            <div className="mt-2 flex flex-wrap gap-1">
              {Object.keys(dash.error_categories).length === 0 ? (
                <span className="text-xs text-slate-500">No error clusters yet</span>
              ) : (
                Object.entries(dash.error_categories).map(([cat, count]) => (
                  <Badge key={cat} variant="warning">
                    {cat}: {count}
                  </Badge>
                ))
              )}
            </div>
          </div>
        </div>

        {/* Objective Coverage & Common Difficulties */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Card className="border-indigo-100/80">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Award className="h-4 w-4 text-indigo-600" />
                Learning Objective Evidence Coverage
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              {dash.objective_coverage.map((obj) => {
                const avgPct = Math.round(obj.avg_p_mastery * 100);
                return (
                  <div key={obj.objective_id} className="rounded-lg border border-slate-200 p-3 space-y-1.5 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-slate-900">
                        <Badge variant="indigo" className="mr-1.5">{obj.code}</Badge>
                        {obj.title}
                      </span>
                      <span className="font-bold text-indigo-700">Avg BKT: {avgPct}%</span>
                    </div>
                    <div className="h-2 w-full rounded-full bg-slate-100 overflow-hidden">
                      <div className="h-full bg-indigo-600 rounded-full" style={{ width: `${Math.max(4, avgPct)}%` }} />
                    </div>
                    <div className="flex gap-3 text-[11px] text-slate-500">
                      <span>Demonstrated: {obj.demonstrated_count}</span>
                      <span>Needs support: {obj.needs_support_count}</span>
                      <span>KCs mapped: {obj.mapped_kc_count}</span>
                    </div>
                  </div>
                );
              })}
            </CardContent>
          </Card>

          <Card className="border-amber-200/70">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <AlertTriangle className="h-4 w-4 text-amber-600" />
                Common Difficulties &amp; Struggle Clusters
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2.5 text-xs">
              {dash.common_difficulties.map((item) => (
                <div
                  key={item.kc_key}
                  className="flex items-center justify-between rounded-lg border border-slate-200 p-3"
                >
                  <div>
                    <div className="font-semibold text-slate-900">{item.kc_name}</div>
                    <div className="text-[11px] text-slate-500">
                      Avg P(Mastery): {Math.round(item.avg_p_mastery * 100)}%
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge variant={item.failure_events > 0 ? "warning" : "success"}>
                      {item.failure_events} failures
                    </Badge>
                    <Badge variant={item.students_needing_support > 0 ? "destructive" : "outline"}>
                      {item.students_needing_support} struggling
                    </Badge>
                  </div>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>

        {/* Per-Student Evidence & Explainable Recommendation Matrix */}
        <Card className="border-indigo-100/80">
          <CardHeader>
            <CardTitle className="text-base">
              Student Evidence Matrix &amp; Explainable Recommendations
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {dash.student_progress.length === 0 ? (
              <p className="text-xs text-slate-500">No students have joined or attempted diagnostics yet.</p>
            ) : (
              dash.student_progress.map((stu) => (
                <div
                  key={stu.student_id}
                  className="rounded-xl border border-slate-200 bg-white p-4 space-y-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="text-sm font-bold text-slate-900">{stu.full_name}</div>
                      <div className="text-xs text-slate-500">{stu.email}</div>
                    </div>
                    {stu.latest_recommendation && (
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge variant="indigo">
                          Action: {stu.latest_recommendation.action}
                        </Badge>
                        <Badge variant="outline">
                          Source: {stu.latest_recommendation.decision_source}
                        </Badge>
                        {typeof stu.latest_recommendation.ml_risk_score === "number" && (
                          <Badge
                            variant={
                              stu.latest_recommendation.ml_risk_score >= 0.65 ? "warning" : "success"
                            }
                          >
                            ML Risk: {Math.round(stu.latest_recommendation.ml_risk_score * 100)}%
                          </Badge>
                        )}
                      </div>
                    )}
                  </div>

                  {stu.latest_recommendation && (
                    <p className="text-xs text-slate-700 rounded-lg bg-slate-50 border border-slate-200 px-3 py-2">
                      <strong>Explanation:</strong> {stu.latest_recommendation.explanation}
                    </p>
                  )}

                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">
                    {stu.kc_states.map((st) => (
                      <div
                        key={st.kc_id}
                        className="rounded-lg border border-slate-200 p-2.5 text-[11px] space-y-1"
                      >
                        <div className="font-semibold text-slate-900 truncate">{st.kc_name}</div>
                        <div className="flex items-center justify-between">
                          <Badge
                            variant={
                              st.mastery_status === "demonstrated"
                                ? "success"
                                : st.mastery_status === "needs_support"
                                ? "warning"
                                : "outline"
                            }
                          >
                            {st.mastery_status}
                          </Badge>
                          <span className="font-mono font-bold text-indigo-700">
                            {Math.round(st.p_mastery * 100)}%
                          </span>
                        </div>
                        <div className="text-slate-500">
                          Attempts: {st.attempts_count} · Streak err: {st.consecutive_errors}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        {/* Teacher Override Controls */}
        {dash.student_progress.length > 0 && (
          <Card className="border-indigo-200">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Sliders className="h-4 w-4 text-indigo-600" />
                Teacher Pedagogical Override &amp; KC Control
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4 text-xs">
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                <div className="space-y-1">
                  <Label className="text-xs">Student</Label>
                  <select
                    value={ovStudentId || dash.student_progress[0]?.student_id || ""}
                    onChange={(e) => setOvStudentId(e.target.value)}
                    className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-2 text-xs"
                  >
                    {dash.student_progress.map((s) => (
                      <option key={s.student_id} value={s.student_id}>
                        {s.full_name} ({s.email})
                      </option>
                    ))}
                  </select>
                </div>

                <div className="space-y-1">
                  <Label className="text-xs">Knowledge Component</Label>
                  <select
                    value={ovKcId || dash.student_progress[0]?.kc_states[0]?.kc_id || ""}
                    onChange={(e) => setOvKcId(e.target.value)}
                    className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-2 text-xs"
                  >
                    {dash.student_progress[0]?.kc_states.map((k) => (
                      <option key={k.kc_id} value={k.kc_id}>
                        {k.kc_name}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="space-y-1">
                  <Label className="text-xs">Forced Next Action</Label>
                  <select
                    value={ovAction}
                    onChange={(e) => setOvAction(e.target.value)}
                    className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-2 text-xs"
                  >
                    <option value="remediate">remediate</option>
                    <option value="review_prerequisite">review_prerequisite</option>
                    <option value="practice_kc">practice_kc</option>
                    <option value="advance">advance</option>
                  </select>
                </div>

                <div className="space-y-1">
                  <Label className="text-xs">Override Mastery Status</Label>
                  <select
                    value={ovMastery}
                    onChange={(e) => setOvMastery(e.target.value)}
                    className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-2 text-xs"
                  >
                    <option value="needs_support">needs_support</option>
                    <option value="developing">developing</option>
                    <option value="demonstrated">demonstrated</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-center">
                <div className="sm:col-span-2 space-y-1">
                  <Label className="text-xs">Audit Reason (Logged in xAPI Store)</Label>
                  <Input
                    value={ovReason}
                    onChange={(e) => setOvReason(e.target.value)}
                    className="h-9 text-xs"
                  />
                </div>
                <div className="flex flex-col gap-1.5 pt-4">
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={ovLocked}
                      onChange={(e) => setOvLocked(e.target.checked)}
                    />
                    Lock KC progression
                  </label>
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={ovReassess}
                      onChange={(e) => setOvReassess(e.target.checked)}
                    />
                    Require Reassessment
                  </label>
                </div>
              </div>

              <div className="flex items-center justify-between">
                {ovBanner ? (
                  <span className="inline-flex items-center gap-1.5 text-emerald-700 font-medium">
                    <CheckCircle2 className="h-4 w-4" />
                    Teacher override persisted and student recommendation updated!
                  </span>
                ) : (
                  <span />
                )}
                <Button
                  type="button"
                  onClick={() => overrideMut.mutate()}
                  disabled={overrideMut.isPending}
                >
                  Apply Teacher Override
                </Button>
              </div>
            </CardContent>
          </Card>
        )}

        {/* ML Benchmark, Literature Comparison & Student A vs B Trajectories */}
        {benchmark && (
          <Card className="border-emerald-200/80">
            <CardHeader className="themed-muted">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <CardTitle className="flex items-center gap-2 text-base">
                  <Activity className="h-4 w-4 text-emerald-600" />
                  Empirical ML Benchmark &amp; SOTA Literature Comparison
                </CardTitle>
                {benchmark.ml_evaluation && (
                  <Badge variant="success">
                    Temporal Anti-Leakage Split: {benchmark.ml_evaluation.leakage_check.toUpperCase()} (Train={benchmark.ml_evaluation.train_rows} / Test={benchmark.ml_evaluation.test_rows})
                  </Badge>
                )}
              </div>
            </CardHeader>
            <CardContent className="space-y-5 pt-4 text-xs">
              {benchmark.ml_evaluation && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div className="rounded-xl border border-slate-200 p-3.5 space-y-1.5">
                    <div className="text-[11px] font-bold uppercase text-slate-500">
                      Baseline ({benchmark.ml_evaluation.baseline.model_name})
                    </div>
                    <div className="flex gap-4 font-mono text-sm font-bold">
                      <span>Acc: {benchmark.ml_evaluation.baseline.accuracy}</span>
                      <span>F1: {benchmark.ml_evaluation.baseline.f1_score}</span>
                      <span>AUC: {benchmark.ml_evaluation.baseline.roc_auc}</span>
                    </div>
                  </div>
                  <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-3.5 space-y-1.5">
                    <div className="text-[11px] font-bold uppercase text-emerald-800">
                      Selected Serving Model ({benchmark.ml_evaluation.complex.model_name})
                    </div>
                    <div className="flex gap-4 font-mono text-sm font-bold text-emerald-700">
                      <span>Acc: {benchmark.ml_evaluation.complex.accuracy}</span>
                      <span>F1: {benchmark.ml_evaluation.complex.f1_score}</span>
                      <span>AUC: {benchmark.ml_evaluation.complex.roc_auc}</span>
                    </div>
                  </div>
                </div>
              )}

              <div className="overflow-x-auto rounded-xl border border-slate-200">
                <table className="w-full text-left">
                  <thead className="themed-muted text-[11px] uppercase">
                    <tr>
                      <th className="px-3 py-2 border-b">Adaptive Architecture</th>
                      <th className="px-3 py-2 border-b">Interpretability</th>
                      <th className="px-3 py-2 border-b">Cold-Start</th>
                      <th className="px-3 py-2 border-b">Error Bursts</th>
                      <th className="px-3 py-2 border-b">Empirical Notes</th>
                    </tr>
                  </thead>
                  <tbody>
                    {benchmark.architecture_comparison.map((row, idx) => (
                      <tr key={idx} className="border-b last:border-0">
                        <td className="px-3 py-2 font-semibold">{row.method}</td>
                        <td className="px-3 py-2">{row.interpretability}</td>
                        <td className="px-3 py-2">{row.cold_start}</td>
                        <td className="px-3 py-2">
                          <Badge variant={row.captures_error_bursts ? "success" : "outline"}>
                            {row.captures_error_bursts ? "Yes" : "No"}
                          </Badge>
                        </td>
                        <td className="px-3 py-2 text-slate-600">{row.accuracy_notes}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {benchmark.cohort_benchmarks.length > 0 && (
                <div className="space-y-2">
                  <div className="text-[11px] font-bold uppercase text-slate-500">
                    Cohort Trajectory Benchmark (Student A vs Student B in Live PostgreSQL)
                  </div>
                  <div className="overflow-x-auto rounded-xl border border-slate-200">
                    <table className="w-full text-left">
                      <thead className="themed-muted text-[11px] uppercase">
                        <tr>
                          <th className="px-3 py-2 border-b">Learner</th>
                          <th className="px-3 py-2 border-b">Avg P(Mastery)</th>
                          <th className="px-3 py-2 border-b">Demonstrated</th>
                          <th className="px-3 py-2 border-b">Needs Support</th>
                          <th className="px-3 py-2 border-b">Accuracy</th>
                          <th className="px-3 py-2 border-b">Attempts</th>
                        </tr>
                      </thead>
                      <tbody>
                        {benchmark.cohort_benchmarks.map((s) => (
                          <tr key={s.student_id} className="border-b last:border-0">
                            <td className="px-3 py-2 font-semibold">
                              {s.full_name} <span className="text-slate-400 font-normal">({s.email})</span>
                            </td>
                            <td className="px-3 py-2 font-mono font-bold">
                              {Math.round(s.avg_p_mastery * 100)}%
                            </td>
                            <td className="px-3 py-2">{s.demonstrated_pct}%</td>
                            <td className="px-3 py-2">{s.needs_support_count}</td>
                            <td className="px-3 py-2">{s.accuracy_pct}%</td>
                            <td className="px-3 py-2">{s.total_attempts}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>
        )}

        {/* LLM Provider Chain Health & Live AI Verification Panel */}
        {llmHealth && (
          <Card className="border-slate-200">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-sm">
                <Cpu className="h-4 w-4 text-slate-600" />
                LLM Auto-Cycling Provider Chain Health &amp; Live AI Verification (Zero Key Exposure)
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4 text-xs">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                {llmHealth.providers.map((p, idx) => (
                  <div key={idx} className="rounded-lg border border-slate-200 p-3 space-y-1">
                    <div className="font-bold uppercase text-slate-900">{String(p.provider)}</div>
                    <div className="flex items-center justify-between">
                      <Badge variant={p.circuit_state === "CLOSED" ? "success" : "warning"}>
                        {String(p.circuit_state)}
                      </Badge>
                      <span className="text-[11px] text-slate-500">
                        {p.configured ? "Configured" : "Unconfigured"}
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-500">
                      OK: {String(p.success_count)} · Fail: {String(p.failure_count)}
                    </div>
                  </div>
                ))}
              </div>

              {/* Educathon Live Nonsense / Real-AI Test & Activity Log */}
              <div className="rounded-xl border border-indigo-200 p-3.5 space-y-2.5 themed-muted">
                <div className="font-semibold text-slate-900">
                  Live AI Verification Harness (Auto-Cycling Rotation + Activity Log)
                </div>
                <div className="flex flex-wrap gap-2">
                  <Input
                    value={verifyPrompt}
                    onChange={(e) => setVerifyPrompt(e.target.value)}
                    className="flex-1 min-w-[240px] h-8 text-xs"
                  />
                  <Button
                    type="button"
                    size="sm"
                    onClick={handleRunVerifyTest}
                    disabled={verifyingLlm}
                    className="h-8"
                  >
                    {verifyingLlm ? "Calling ProviderChain..." : "Run Live AI Test"}
                  </Button>
                </div>
                {verifyResult && (
                  <div className="rounded-lg border border-slate-200 bg-white p-2.5 space-y-1">
                    <div className="flex flex-wrap items-center gap-2 text-[11px]">
                      <Badge variant={verifyResult.ok ? "success" : "destructive"}>
                        {verifyResult.ok ? "LIVE AI OK" : "FALLBACK/ERR"}
                      </Badge>
                      <Badge variant="indigo">Provider: {verifyResult.provider_used}</Badge>
                      <span>{verifyResult.latency_ms} ms</span>
                      <span>Log Entries: {verifyResult.activity_count}</span>
                    </div>
                    <p className="text-slate-800 whitespace-pre-wrap">{verifyResult.reply}</p>
                  </div>
                )}
              </div>
            </CardContent>
          </Card>
        )}
      </div>
    </AppShell>
  );
}
