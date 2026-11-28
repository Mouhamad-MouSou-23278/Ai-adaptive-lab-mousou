"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, BookOpen, CheckCircle2, Code2, Database, Languages, Sparkles, Zap } from "lucide-react";
import {
  approveLessonVersion,
  getCourseLesson,
  getCourseLessonArabic,
  recordLearningEvent,
  traceCodeExecution,
  VisualizerTraceResult,
} from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { AppShell } from "@/components/layout/AppShell";
import CodeAnimationStudio from "@/components/workspace/CodeAnimationStudio";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

export default function LessonViewerPage() {
  const { courseId, lessonId } = useParams<{ courseId: string; lessonId: string }>();
  const router = useRouter();
  const queryClient = useQueryClient();
  const { user, loading } = useAuthStore();
  const [showAlt, setShowAlt] = useState(false);
  const [lessonLang, setLessonLang] = useState<"en" | "ar">("en");
  const [lessonTrace, setLessonTrace] = useState<VisualizerTraceResult | null>(null);
  const [tracingCode, setTracingCode] = useState(false);
  const [showStudio, setShowStudio] = useState(false);

  useEffect(() => {
    if (!loading && !user) router.replace("/login");
  }, [loading, user, router]);

  const { data: lesson, isLoading } = useQuery({
    queryKey: ["lesson", courseId, lessonId],
    queryFn: () => getCourseLesson(courseId, lessonId),
    enabled: !!user && !!courseId && !!lessonId,
  });

  const { data: arLesson, isLoading: loadingAr } = useQuery({
    queryKey: ["lesson-ar", courseId, lessonId],
    queryFn: () => getCourseLessonArabic(courseId, lessonId),
    enabled: !!user && !!courseId && !!lessonId && lessonLang === "ar",
  });

  // Record viewed_lesson xAPI telemetry once loaded cleanly
  useEffect(() => {
    if (!lesson || !user) return;
    recordLearningEvent({
      verb: "viewed_lesson",
      object_type: "lesson",
      object_id: lesson.id,
      course_id: lesson.course_id,
      kc_id: lesson.kc_id,
      result_success: true,
    }).catch(() => {});
  }, [lesson?.id, user?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const approveMut = useMutation({
    mutationFn: (versionId: string) => approveLessonVersion(courseId, lessonId, versionId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["lesson", courseId, lessonId] });
      await queryClient.invalidateQueries({ queryKey: ["course-lessons", courseId] });
    },
  });

  if (loading || !user || isLoading || !lesson) {
    return (
      <div className="flex min-h-screen items-center justify-center themed-canvas text-sm text-slate-500">
        Loading Structured Lesson...
      </div>
    );
  }

  const activeVer =
    lesson.versions.find((v) => v.id === lesson.active_version_id) || lesson.versions[0];
  const baseContent = activeVer?.content;
  const content =
    lessonLang === "ar" && arLesson?.ar_content ? arLesson.ar_content : baseContent;
  const isRtl = lessonLang === "ar" && !!arLesson?.ar_content;
  const isInstructor = user.role === "instructor" || user.role === "admin";

  const handleAnimateLessonExample = async () => {
    if (!baseContent) return;
    setTracingCode(true);
    try {
      const code = baseContent.code_example || "";
      const isPython = code.includes("def ") || (!code.includes(";") && !code.includes("class "));
      const res = await traceCodeExecution({
        language: isPython ? "python" : "java",
        code,
        sql_query: baseContent.sql_example || undefined,
        target_language: "bilingual",
      });
      setLessonTrace(res);
      setShowStudio(true);
    } finally {
      setTracingCode(false);
    }
  };

  return (
    <>
      <AppShell title={lesson.title} subtitle={`Knowledge Component: ${lesson.kc_name || lesson.kc_key}`}>
      <div className="max-w-4xl mx-auto space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Link href={`/courses/${courseId}`}>
            <Button variant="outline" size="sm" className="gap-1.5">
              <ArrowLeft className="h-3.5 w-3.5" />
              Course Overview
            </Button>
          </Link>

          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-lg border p-0.5 themed-surface">
              <button
                type="button"
                onClick={() => setLessonLang("en")}
                className={`rounded-md px-2.5 py-1 text-xs font-semibold cursor-pointer ${
                  lessonLang === "en" ? "themed-accent-btn" : "text-slate-600"
                }`}
              >
                English
              </button>
              <button
                type="button"
                onClick={() => setLessonLang("ar")}
                className={`rounded-md px-2.5 py-1 text-xs font-semibold cursor-pointer inline-flex items-center gap-1 ${
                  lessonLang === "ar" ? "themed-accent-btn" : "text-slate-600"
                }`}
              >
                <Languages className="h-3 w-3" />
                {loadingAr && lessonLang === "ar" ? "Translating..." : "العربية"}
              </button>
            </div>
            {activeVer && (
              <>
                <Badge variant={activeVer.is_approved ? "success" : "warning"}>
                  v{activeVer.version_number} · {activeVer.is_approved ? "Instructor Approved" : "Draft"}
                </Badge>
                <Badge variant="outline">Author: {activeVer.generated_by_provider}</Badge>
              </>
            )}
            {isInstructor && activeVer && !activeVer.is_approved && (
              <Button
                size="sm"
                variant="success"
                onClick={() => approveMut.mutate(activeVer.id)}
                disabled={approveMut.isPending}
                className="gap-1"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                Approve Version
              </Button>
            )}
          </div>
        </div>

        {content ? (
          <div className="space-y-5" dir={isRtl ? "rtl" : "ltr"}>
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <BookOpen className="h-4 w-4 text-indigo-600" />
                  Overview &amp; Intuition
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-4 text-sm text-slate-700 leading-relaxed">
                <p>{content.overview}</p>
                {content.alternative_explanation && (
                  <div>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => setShowAlt((v) => !v)}
                      className="gap-1.5 text-xs"
                    >
                      <Sparkles className="h-3.5 w-3.5 text-violet-600" />
                      {showAlt ? "Hide Alternative Explanation" : "See Alternative Visual Explanation"}
                    </Button>
                    {showAlt && (
                      <div className="mt-2 rounded-lg border border-violet-200 bg-violet-50/50 p-3 text-xs text-slate-800">
                        {content.alternative_explanation}
                      </div>
                    )}
                  </div>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-base">Core Concepts</CardTitle>
              </CardHeader>
              <CardContent className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {content.key_concepts.map((kc, idx) => (
                  <div
                    key={idx}
                    className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 space-y-1.5"
                  >
                    <h4 className="font-semibold text-sm text-slate-900">{kc.heading}</h4>
                    <p className="text-xs text-slate-600 leading-relaxed">{kc.explanation}</p>
                  </div>
                ))}
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="flex flex-row items-center justify-between gap-2">
                <CardTitle className="flex items-center gap-2 text-base">
                  <Code2 className="h-4 w-4 text-indigo-600" />
                  {content.code_example_title}
                </CardTitle>
                <Button
                  type="button"
                  size="sm"
                  variant="teal"
                  onClick={handleAnimateLessonExample}
                  disabled={tracingCode}
                  className="gap-1.5 text-xs"
                  dir="ltr"
                >
                  <Zap className="h-3.5 w-3.5" />
                  {tracingCode ? "Building Animation..." : "▶ Animate Full-Screen"}
                </Button>
              </CardHeader>
              <CardContent className="space-y-4">
                <pre dir="ltr" className="overflow-x-auto rounded-lg bg-slate-950 p-4 font-mono text-xs text-slate-100 text-left">
                  {content.code_example}
                </pre>

                {content.sql_example && (
                  <div className="space-y-1.5">
                    <div className="flex items-center gap-1.5 text-xs font-semibold text-cyan-800">
                      <Database className="h-3.5 w-3.5" />
                      PostgreSQL Schema / Query Example
                    </div>
                    <pre dir="ltr" className="overflow-x-auto rounded-lg bg-slate-900 p-4 font-mono text-xs text-cyan-200 text-left">
                      {content.sql_example}
                    </pre>
                  </div>
                )}

                {lessonTrace && !showStudio && (
                  <div className="flex justify-center">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => setShowStudio(true)}
                      className="gap-1.5 text-xs"
                    >
                      <Zap className="h-3.5 w-3.5 text-indigo-600" />
                      Re-open Animation Studio
                    </Button>
                  </div>
                )}
              </CardContent>
            </Card>

            {content.common_pitfalls.length > 0 && (
              <Card className="border-amber-200">
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-base text-amber-900">
                    <AlertTriangle className="h-4 w-4 text-amber-600" />
                    Common Pitfalls to Watch For
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <ul className="list-disc pl-5 space-y-1.5 text-xs text-slate-700">
                    {content.common_pitfalls.map((p, idx) => (
                      <li key={idx}>{p}</li>
                    ))}
                  </ul>
                </CardContent>
              </Card>
            )}

            <Card className="border-emerald-200 bg-emerald-50/30">
              <CardHeader>
                <CardTitle className="text-base text-emerald-900">Hands-On Practice Prompt</CardTitle>
              </CardHeader>
              <CardContent className="text-sm text-slate-800">{content.practice_prompt}</CardContent>
            </Card>
          </div>
        ) : (
          <Card>
            <CardContent className="p-8 text-center text-sm text-slate-500">
              No lesson content versions available.
            </CardContent>
          </Card>
        )}
      </div>
    </AppShell>

    {/* Full-Screen Code Animation Studio Modal */}
    {showStudio && lessonTrace && (
      <CodeAnimationStudio
        trace={lessonTrace}
        sourceFiles={baseContent?.code_example ? { [lesson.kc_key + ".java"]: baseContent.code_example } : {}}
        activeFile={lesson.kc_key + ".java"}
        language="java"
        onClose={() => setShowStudio(false)}
        initialLang="bilingual"
      />
    )}
    </>
  );
}
