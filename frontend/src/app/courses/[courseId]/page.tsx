"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Award,
  BookOpen,
  CheckCircle2,
  ClipboardCheck,
  Compass,
  FlaskConical,
  Lock,
  Play,
  Sparkles,
} from "lucide-react";
import {
  approveLessonVersion,
  createWorkspace,
  generateOrCreateLesson,
  getAdaptiveRecommendation,
  getAdaptiveRoadmap,
  getCourse,
  getCourseLessons,
  getCourseState,
} from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { useThemeStore } from "@/lib/theme";
import { AppShell } from "@/components/layout/AppShell";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

const STATUS_BADGE: Record<string, "success" | "indigo" | "warning" | "outline"> = {
  demonstrated: "success",
  developing: "indigo",
  needs_support: "warning",
  not_assessed: "outline",
};

export default function CourseDetailPage() {
  const { courseId } = useParams<{ courseId: string }>();
  const router = useRouter();
  const queryClient = useQueryClient();
  const { user, loading } = useAuthStore();
  const uiLang = useThemeStore((s) => s.uiLang);
  const [generatingKcId, setGeneratingKcId] = useState<string | null>(null);
  const [launchingLabId, setLaunchingLabId] = useState<string | null>(null);

  useEffect(() => {
    if (!loading && !user) router.replace("/login");
  }, [loading, user, router]);

  const { data: course, isLoading } = useQuery({
    queryKey: ["course", courseId],
    queryFn: () => getCourse(courseId),
    enabled: !!user && !!courseId,
  });

  const { data: lessons = [] } = useQuery({
    queryKey: ["course-lessons", courseId],
    queryFn: () => getCourseLessons(courseId),
    enabled: !!user && !!courseId,
  });

  const { data: stateRes } = useQuery({
    queryKey: ["course-state", courseId],
    queryFn: () => getCourseState(courseId),
    enabled: !!user && !!courseId,
  });

  const { data: recommendation } = useQuery({
    queryKey: ["adaptive-rec", courseId],
    queryFn: () => getAdaptiveRecommendation(courseId),
    enabled: !!user && !!courseId,
  });

  const { data: roadmap } = useQuery({
    queryKey: ["adaptive-roadmap", courseId],
    queryFn: () => getAdaptiveRoadmap(courseId),
    enabled: !!user && !!courseId,
  });

  const genLessonMut = useMutation({
    mutationFn: async (kc: { id: string; name: string }) => {
      setGeneratingKcId(kc.id);
      return generateOrCreateLesson(courseId, {
        course_id: courseId,
        kc_id: kc.id,
        title: kc.name,
        include_sql: true,
      });
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["course-lessons", courseId] });
      setGeneratingKcId(null);
    },
    onSettled: () => setGeneratingKcId(null),
  });

  const approveMut = useMutation({
    mutationFn: ({ lessonId, versionId }: { lessonId: string; versionId: string }) =>
      approveLessonVersion(courseId, lessonId, versionId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["course-lessons", courseId] });
    },
  });

  const handleLaunchLab = async (labId: string) => {
    setLaunchingLabId(labId);
    try {
      const ws = await createWorkspace(labId);
      router.push(`/workspace/${ws.id}`);
    } finally {
      setLaunchingLabId(null);
    }
  };

  if (loading || !user || isLoading || !course) {
    return (
      <div className="flex min-h-screen items-center justify-center themed-canvas text-sm text-slate-500">
        Loading Course Blueprint...
      </div>
    );
  }

  const isInstructor = user.role === "instructor" || user.role === "admin";
  const kcStateMap = Object.fromEntries(
    (stateRes?.kc_states || []).map((s) => [s.kc_id, s])
  );

  return (
    <AppShell title={`${course.code}: ${course.title}`} subtitle={course.description}>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link href="/courses">
            <Button variant="outline" size="sm" className="gap-1.5">
              <ArrowLeft className="h-3.5 w-3.5" />
              All Courses
            </Button>
          </Link>
          <div className="flex flex-wrap items-center gap-2">
            <Link href={`/courses/${courseId}/diagnostic`}>
              <Button size="sm" variant="teal" className="gap-1.5">
                <ClipboardCheck className="h-4 w-4" />
                Diagnostic Assessment (5 Formats)
              </Button>
            </Link>
            {isInstructor && (
              <Link href={`/instructor/analytics/${courseId}`}>
                <Button size="sm" className="gap-1.5">
                  Instructor Dashboard
                  <ArrowRight className="h-3.5 w-3.5" />
                </Button>
              </Link>
            )}
          </div>
        </div>

        {/* Next Best Action Adaptive Recommendation Card */}
        {recommendation && (
          <Card className="border-indigo-200 bg-gradient-to-r from-indigo-50/70 via-white to-cyan-50/70">
            <CardContent className="p-5 flex flex-col md:flex-row md:items-center justify-between gap-4">
              <div className="space-y-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="indigo" className="gap-1">
                    <Compass className="h-3 w-3" />
                    Recommended Next Action: {recommendation.action.replaceAll("_", " ")}
                  </Badge>
                  <Badge variant="outline">
                    Source: {recommendation.decision_source}
                  </Badge>
                  <Badge variant="violet">
                    Confidence: {Math.round(recommendation.confidence * 100)}%
                  </Badge>
                  {typeof recommendation.ml_risk_score === "number" && (
                    <Badge variant={recommendation.ml_risk_score >= 0.65 ? "warning" : "success"}>
                      ML Struggle Risk: {Math.round(recommendation.ml_risk_score * 100)}%
                    </Badge>
                  )}
                </div>
                <p className="text-sm font-medium text-slate-900">{recommendation.explanation}</p>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                {recommendation.lesson_id && (
                  <Link href={`/courses/${courseId}/lessons/${recommendation.lesson_id}`}>
                    <Button size="sm" className="gap-1.5">
                      <BookOpen className="h-3.5 w-3.5" />
                      Open Recommended Lesson
                    </Button>
                  </Link>
                )}
                {recommendation.action === "complete_diagnostic" && (
                  <Link href={`/courses/${courseId}/diagnostic`}>
                    <Button size="sm" className="gap-1.5">
                      Take Diagnostic
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Button>
                  </Link>
                )}
              </div>
            </CardContent>
          </Card>
        )}

        {/* Dynamic Personalized Learning Roadmap + Weakness ML Coach */}
        {roadmap && (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <Card className="lg:col-span-2 border-emerald-200/80">
              <CardHeader className="themed-muted">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <CardTitle className="flex items-center gap-2 text-base">
                    <Compass className="h-4 w-4 text-emerald-600" />
                    Personalized Adaptive Learning Roadmap
                  </CardTitle>
                  <Badge variant="success">{roadmap.pacing_mode.replaceAll("_", " ")}</Badge>
                </div>
                {(uiLang === "en" || uiLang === "bilingual") && (
                  <p className="text-xs text-slate-700 mt-1">{roadmap.pacing_label_en}</p>
                )}
                {(uiLang === "ar" || uiLang === "bilingual") && (
                  <p dir="rtl" className="text-xs text-slate-700 mt-1 font-sans">
                    {roadmap.pacing_label_ar}
                  </p>
                )}
              </CardHeader>
              <CardContent className="space-y-3 pt-4">
                {roadmap.steps.map((step) => {
                  const phaseBadge: "warning" | "indigo" | "success" | "outline" =
                    step.phase === "remediate_now"
                      ? "warning"
                      : step.phase === "current_focus"
                      ? "indigo"
                      : step.phase === "mastered"
                      ? "success"
                      : "outline";
                  return (
                    <div
                      key={step.kc_id}
                      className="rounded-xl border border-slate-200 p-3.5 space-y-2 themed-surface"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="flex h-6 w-6 items-center justify-center rounded-full themed-accent-btn text-[11px] font-bold">
                            {step.step_index}
                          </span>
                          <span className="font-semibold text-sm">{step.kc_name}</span>
                          <Badge variant={phaseBadge}>{step.phase.replaceAll("_", " ")}</Badge>
                        </div>
                        <div className="flex items-center gap-2 text-xs">
                          <span className="font-mono font-bold text-indigo-700">
                            BKT {Math.round(step.p_mastery * 100)}%
                          </span>
                          {typeof step.ml_struggle_risk === "number" && (
                            <Badge variant={step.ml_struggle_risk >= 0.65 ? "warning" : "outline"}>
                              Risk {Math.round(step.ml_struggle_risk * 100)}%
                            </Badge>
                          )}
                        </div>
                      </div>

                      {(uiLang === "en" || uiLang === "bilingual") && (
                        <div className="text-xs text-slate-600">{step.recommended_modality_en}</div>
                      )}
                      {(uiLang === "ar" || uiLang === "bilingual") && (
                        <div dir="rtl" className="text-xs text-slate-600 font-sans">
                          {step.recommended_modality_ar}
                        </div>
                      )}

                      <div className="flex flex-wrap items-center gap-2 pt-1">
                        {step.lesson_id && (
                          <Link href={`/courses/${courseId}/lessons/${step.lesson_id}`}>
                            <Button size="sm" variant="outline" className="h-7 text-xs gap-1">
                              <BookOpen className="h-3 w-3" />
                              Lesson: {step.lesson_title}
                            </Button>
                          </Link>
                        )}
                        {step.linked_lab_id && (
                          <Button
                            size="sm"
                            variant="teal"
                            onClick={() => handleLaunchLab(step.linked_lab_id!)}
                            disabled={launchingLabId === step.linked_lab_id}
                            className="h-7 text-xs gap-1"
                          >
                            <Play className="h-3 w-3" />
                            Launch Integrated Lab
                          </Button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </CardContent>
            </Card>

            {/* Student Weakness & Misconception Coach */}
            <Card className="border-amber-200/80">
              <CardHeader className="themed-muted">
                <CardTitle className="flex items-center justify-between text-base">
                  <span className="flex items-center gap-2">
                    <Sparkles className="h-4 w-4 text-amber-600" />
                    Weakness &amp; Struggle Coach
                  </span>
                  <Badge variant={roadmap.weakness_report.certain_but_wrong_count > 0 ? "warning" : "success"}>
                    Obj {roadmap.weakness_report.objective_completion_pct}%
                  </Badge>
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 pt-4 text-xs">
                {(uiLang === "en" || uiLang === "bilingual") && (
                  <p className="rounded-lg border border-slate-200 p-2.5 leading-relaxed themed-muted">
                    {roadmap.weakness_report.coaching_summary_en}
                  </p>
                )}
                {(uiLang === "ar" || uiLang === "bilingual") && (
                  <p dir="rtl" className="rounded-lg border border-slate-200 p-2.5 leading-relaxed themed-muted font-sans">
                    {roadmap.weakness_report.coaching_summary_ar}
                  </p>
                )}

                {roadmap.weakness_report.certain_but_wrong_count > 0 && (
                  <div className="rounded-lg border border-rose-200 bg-rose-50/70 p-2.5 space-y-1">
                    <div className="font-bold text-rose-800">
                      {roadmap.weakness_report.certain_but_wrong_count} High-Confidence Misconception(s)
                    </div>
                    {roadmap.weakness_report.misconceptions.map((m, idx) => (
                      <div key={idx} className="text-[11px] text-rose-700">
                        • {m.kc_name}: {m.label}
                      </div>
                    ))}
                  </div>
                )}

                {Object.keys(roadmap.weakness_report.error_taxonomy).length > 0 && (
                  <div className="space-y-1">
                    <div className="font-semibold text-[11px] uppercase tracking-wider text-slate-500">
                      ProgSnap2 Error Taxonomy
                    </div>
                    <div className="flex flex-wrap gap-1">
                      {Object.entries(roadmap.weakness_report.error_taxonomy).map(([errKey, cnt]) => (
                        <Badge key={errKey} variant="warning">
                          {errKey}: {cnt}
                        </Badge>
                      ))}
                    </div>
                  </div>
                )}

                {roadmap.weakness_report.top_bottlenecks.length > 0 && (
                  <div className="space-y-1.5">
                    <div className="font-semibold text-[11px] uppercase tracking-wider text-slate-500">
                      Top Concept Bottlenecks
                    </div>
                    {roadmap.weakness_report.top_bottlenecks.map((b) => (
                      <div key={b.kc_id} className="flex items-center justify-between rounded-lg border px-2.5 py-1.5">
                        <span className="font-medium truncate">{b.kc_name}</span>
                        <span className="font-mono text-[11px] text-amber-700">
                          W={b.weakness_score.toFixed(2)}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        )}

        {/* Objectives & Topological KC Mastery Grid */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <Card className="lg:col-span-2 border-indigo-100/80">
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Award className="h-4 w-4 text-indigo-600" />
                Knowledge Components (Prerequisite Order) &amp; BKT Mastery
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              {course.knowledge_components.map((kc) => {
                const st = kcStateMap[kc.id];
                const matchingLesson = lessons.find((l) => l.kc_id === kc.id);
                const latestVer = matchingLesson?.versions[0];
                const pPct = st ? Math.round(st.p_mastery * 100) : Math.round(kc.bkt_p_l0 * 100);
                const status = st?.mastery_status || "not_assessed";

                return (
                  <div
                    key={kc.id}
                    className="rounded-xl border border-slate-200 bg-white p-4 space-y-2.5"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-sm text-slate-900">{kc.name}</span>
                          <Badge variant={STATUS_BADGE[status] || "outline"}>
                            {status.replace("_", " ")}
                          </Badge>
                          {kc.is_locked && (
                            <Badge variant="warning" className="gap-1">
                              <Lock className="h-3 w-3" /> Locked
                            </Badge>
                          )}
                        </div>
                        <p className="text-xs text-slate-500 mt-0.5">
                          Key: <code className="font-mono">{kc.kc_key}</code> · Difficulty{" "}
                          {kc.difficulty}/5
                          {kc.prerequisites.length > 0 &&
                            ` · Prereqs: ${kc.prerequisites.join(", ")}`}
                        </p>
                      </div>

                      <div className="text-right">
                        <div className="text-xs font-bold text-indigo-700">
                          P(Mastery): {pPct}%
                        </div>
                        <div className="text-[11px] text-slate-500">
                          {st ? `${st.correct_count}/${st.attempts_count} correct` : "0 attempts"}
                        </div>
                      </div>
                    </div>

                    {/* BKT Probability Bar */}
                    <div className="h-2 w-full rounded-full bg-slate-100 overflow-hidden">
                      <div
                        className={`h-full rounded-full transition-all ${
                          status === "demonstrated"
                            ? "bg-emerald-500"
                            : status === "needs_support"
                            ? "bg-amber-500"
                            : "bg-indigo-500"
                        }`}
                        style={{ width: `${Math.max(4, pPct)}%` }}
                      />
                    </div>

                    {st?.override_reason && (
                      <div className="flex items-center gap-1.5 text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded-md px-2.5 py-1">
                        <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                        Instructor note: {st.override_reason}
                      </div>
                    )}

                    {/* Lesson Actions */}
                    <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                      {matchingLesson ? (
                        <div className="flex flex-wrap items-center gap-2">
                          <Link href={`/courses/${courseId}/lessons/${matchingLesson.id}`}>
                            <Button size="sm" variant="outline" className="h-7 text-xs gap-1">
                              <BookOpen className="h-3 w-3" />
                              Open Lesson ({matchingLesson.status})
                            </Button>
                          </Link>
                          {isInstructor && latestVer && !latestVer.is_approved && (
                            <Button
                              size="sm"
                              variant="success"
                              onClick={() =>
                                approveMut.mutate({
                                  lessonId: matchingLesson.id,
                                  versionId: latestVer.id,
                                })
                              }
                              disabled={approveMut.isPending}
                              className="h-7 text-xs gap-1"
                            >
                              <CheckCircle2 className="h-3 w-3" />
                              Approve v{latestVer.version_number} for Students
                            </Button>
                          )}
                        </div>
                      ) : isInstructor ? (
                        <Button
                          size="sm"
                          variant="ai"
                          onClick={() => genLessonMut.mutate(kc)}
                          disabled={generatingKcId === kc.id}
                          className="h-7 text-xs gap-1"
                        >
                          <Sparkles className="h-3 w-3" />
                          {generatingKcId === kc.id
                            ? "Generating Lesson..."
                            : "Generate Draft Lesson"}
                        </Button>
                      ) : (
                        <span className="text-[11px] text-slate-400">
                          Awaiting instructor-approved lesson
                        </span>
                      )}
                    </div>
                  </div>
                );
              })}
            </CardContent>
          </Card>

          {/* Learning Objectives & Linked Practical Virtual Labs */}
          <div className="space-y-6">
            <Card className="border-indigo-100/80">
              <CardHeader>
                <CardTitle className="text-sm">Learning Objectives</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                {course.objectives.map((obj) => (
                  <div
                    key={obj.id}
                    className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 text-xs space-y-1"
                  >
                    <div className="flex items-center justify-between">
                      <Badge variant="indigo">{obj.code}</Badge>
                      {obj.is_required && <span className="text-[10px] text-slate-500">Required</span>}
                    </div>
                    <div className="font-semibold text-slate-900">{obj.title}</div>
                    {obj.description && <p className="text-slate-600">{obj.description}</p>}
                  </div>
                ))}
              </CardContent>
            </Card>

            <Card className="border-indigo-100/80">
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-sm">
                  <FlaskConical className="h-4 w-4 text-cyan-600" />
                  Linked Virtual Coding Labs
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2.5">
                {course.linked_labs.length === 0 ? (
                  <p className="text-xs text-slate-500">
                    No Virtual Labs linked yet. Instructors can link labs in Course Design or Lab Setup.
                  </p>
                ) : (
                  course.linked_labs.map((lab) => (
                    <div
                      key={`${lab.lab_id}-${lab.kc_id}`}
                      className="rounded-lg border border-cyan-100 bg-cyan-50/30 p-3 text-xs flex items-center justify-between gap-2"
                    >
                      <div>
                        <div className="font-semibold text-slate-900">{lab.course_name}</div>
                        <div className="text-[11px] text-slate-500">
                          KC: {lab.kc_key} · {lab.template_id}
                        </div>
                      </div>
                      <Button
                        size="sm"
                        onClick={() => handleLaunchLab(lab.lab_id)}
                        disabled={launchingLabId === lab.lab_id}
                        className="h-7 text-xs gap-1 shrink-0"
                      >
                        <Play className="h-3 w-3" />
                        Open Lab
                      </Button>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
