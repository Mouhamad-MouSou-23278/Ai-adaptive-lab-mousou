"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { BookOpen, Compass, HelpCircle, Lightbulb, RefreshCw, Send, Sparkles } from "lucide-react";
import {
  askPersonalTutor,
  CourseBlueprint,
  getAdaptiveRecommendation,
  getCourses,
  TutorAskResponse,
} from "@/lib/api";
import { useThemeStore } from "@/lib/theme";
import { Diagnostic } from "@/lib/websocket";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";

interface TutorEntry {
  id: string;
  mode: string;
  question: string;
  response?: TutorAskResponse;
  error?: string;
}

export function AdaptiveTutorPanel({
  activeCode,
  terminalStderr,
  diagnostics,
  sqlError,
}: {
  activeCode: string;
  terminalStderr: string;
  diagnostics: Diagnostic[];
  sqlError: string | null;
}) {
  const uiLang = useThemeStore((s) => s.uiLang);
  const { data: courses = [] } = useQuery<CourseBlueprint[]>({
    queryKey: ["courses"],
    queryFn: getCourses,
  });

  const [selectedCourseId, setSelectedCourseId] = useState<string>("");
  const [selectedKcId, setSelectedKcId] = useState<string>("");
  const [mode, setMode] = useState<
    "hint" | "explain" | "alternative_explanation" | "debugging" | "reassess_check"
  >("hint");
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [history, setHistory] = useState<TutorEntry[]>([]);

  const effectiveCourseId = selectedCourseId || courses[0]?.id || "";
  const activeCourse = courses.find((c) => c.id === effectiveCourseId);

  const { data: recommendation, refetch: refetchRec } = useQuery({
    queryKey: ["adaptive-rec", effectiveCourseId],
    queryFn: () => getAdaptiveRecommendation(effectiveCourseId),
    enabled: !!effectiveCourseId,
  });

  const effectiveKcId =
    selectedKcId || recommendation?.kc_id || activeCourse?.knowledge_components[0]?.id || "";

  const recentErrorBlob = [
    ...diagnostics.map((d) => `${d.file}:${d.line ?? "?"}: ${d.message}`),
    sqlError ? `SQL Error: ${sqlError}` : "",
    terminalStderr ? terminalStderr.slice(-600) : "",
  ]
    .filter(Boolean)
    .join("\n");

  const handleAsk = async (preset?: string) => {
    const q = (preset ?? question).trim();
    if (!q || asking) return;
    setAsking(true);
    if (!preset) setQuestion("");
    try {
      const res = await askPersonalTutor({
        course_id: effectiveCourseId || undefined,
        kc_id: effectiveKcId || undefined,
        mode,
        question: q,
        code_snippet: activeCode.slice(0, 3500) || undefined,
        recent_error: recentErrorBlob || undefined,
        target_language: uiLang,
      });
      setHistory((prev) => [...prev, { id: `t_${Date.now()}`, mode, question: q, response: res }]);
    } catch {
      setHistory((prev) => [
        ...prev,
        { id: `t_${Date.now()}`, mode, question: q, error: "Tutor service temporarily unavailable." },
      ]);
    } finally {
      setAsking(false);
    }
  };

  return (
    <div className="flex h-full flex-col bg-white">
      {/* Adaptive Guidance Context Header */}
      <div className="border-b border-indigo-100 bg-gradient-to-r from-violet-50/70 via-indigo-50/50 to-cyan-50/60 p-3 space-y-2 text-xs">
        <div className="flex items-center justify-between">
          <span className="flex items-center gap-1.5 font-bold text-indigo-900">
            <Compass className="h-3.5 w-3.5 text-indigo-600" />
            Adaptive Study Tutor
          </span>
          {effectiveCourseId && (
            <button
              type="button"
              onClick={() => refetchRec()}
              className="text-[11px] text-indigo-700 hover:underline flex items-center gap-1 cursor-pointer"
            >
              <RefreshCw className="h-3 w-3" />
              Refresh Plan
            </button>
          )}
        </div>

        {courses.length > 0 ? (
          <div className="grid grid-cols-2 gap-1.5">
            <select
              value={effectiveCourseId}
              onChange={(e) => {
                setSelectedCourseId(e.target.value);
                setSelectedKcId("");
              }}
              className="rounded-md border border-slate-200 bg-white px-2 py-1 text-[11px] text-slate-800"
            >
              {courses.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.code}: {c.title}
                </option>
              ))}
            </select>
            <select
              value={effectiveKcId}
              onChange={(e) => setSelectedKcId(e.target.value)}
              className="rounded-md border border-slate-200 bg-white px-2 py-1 text-[11px] text-slate-800"
            >
              {activeCourse?.knowledge_components.map((kc) => (
                <option key={kc.id} value={kc.id}>
                  {kc.name}
                </option>
              ))}
            </select>
          </div>
        ) : (
          <div className="text-[11px] text-slate-500">
            General tutor active (join a course for BKT mastery adaptation).
          </div>
        )}

        {recommendation && (
          <div className="rounded-lg border border-indigo-200 bg-white/90 p-2 text-[11px] space-y-1">
            <div className="flex items-center justify-between gap-1">
              <Badge variant="indigo" className="text-[10px]">
                Next: {recommendation.action.replace("_", " ")}
              </Badge>
              <span className="text-[10px] text-slate-500">
                Source: {recommendation.decision_source}
              </span>
            </div>
            <p className="text-slate-700 leading-snug">{recommendation.explanation}</p>
          </div>
        )}
      </div>

      {/* Mode Pills */}
      <div className="flex flex-wrap gap-1 border-b border-slate-100 px-3 py-2 bg-slate-50/70">
        {(
          [
            ["hint", "Guided Hint"],
            ["debugging", "Debug Error"],
            ["explain", "Explain Concept"],
            ["alternative_explanation", "Alternative Analogy"],
            ["reassess_check", "Ready Check?"],
          ] as const
        ).map(([m, label]) => (
          <button
            key={m}
            type="button"
            onClick={() => setMode(m)}
            className={`rounded-full px-2 py-0.5 text-[10px] font-medium border cursor-pointer transition-colors ${
              mode === m
                ? "bg-indigo-600 text-white border-indigo-600"
                : "bg-white text-slate-600 border-slate-200 hover:border-indigo-300"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Conversation History */}
      <div className="flex-1 overflow-y-auto p-3 space-y-3 text-xs">
        {history.length === 0 ? (
          <div className="rounded-xl border border-dashed border-indigo-200 bg-indigo-50/30 p-3 text-center space-y-2">
            <Lightbulb className="h-6 w-6 text-indigo-500 mx-auto" />
            <p className="font-medium text-slate-800">Pedagogical Personal Assistant</p>
            <p className="text-[11px] text-slate-500">
              Adapts hints &amp; explanations to your Learner Profile without revealing full graded answers.
            </p>
            <div className="flex flex-wrap justify-center gap-1.5 pt-1">
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => handleAsk("Give me a gentle nudge on my current step.")}
                className="h-7 text-[11px]"
              >
                <HelpCircle className="h-3 w-3 mr-1" />
                Nudge
              </Button>
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => {
                  setMode("alternative_explanation");
                  handleAsk("Explain this concept from a visual analogy perspective.");
                }}
                className="h-7 text-[11px]"
              >
                <BookOpen className="h-3 w-3 mr-1" />
                Analogy
              </Button>
            </div>
          </div>
        ) : (
          history.map((item) => (
            <div key={item.id} className="space-y-1.5">
              <div className="ml-6 rounded-xl bg-indigo-600 px-3 py-2 text-white">
                <div className="text-[10px] opacity-80 uppercase mb-0.5">{item.mode}</div>
                {item.question}
              </div>
              {item.error ? (
                <div className="mr-4 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-rose-800">
                  {item.error}
                </div>
              ) : (
                item.response && (
                  <div className="mr-4 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-slate-800 space-y-1.5">
                    <div className="flex items-center justify-between text-[10px] text-slate-500">
                      <span className="flex items-center gap-1">
                        <Sparkles className="h-3 w-3 text-violet-600" />
                        {item.response.provider_used}
                      </span>
                      <span>Hints used: {item.response.hint_count}</span>
                    </div>
                    <div className="whitespace-pre-wrap leading-relaxed">{item.response.reply}</div>
                    {item.response.suggest_reassessment && (
                      <div className="rounded-md bg-emerald-50 border border-emerald-200 px-2 py-1 text-[10px] text-emerald-800 font-medium">
                        BKT Readiness High — Consider retaking a quick reassessment to unlock Mastery!
                      </div>
                    )}
                  </div>
                )
              )}
            </div>
          ))
        )}
      </div>

      {/* Input */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          handleAsk();
        }}
        className="border-t border-slate-200 p-2.5 flex gap-2 bg-white"
      >
        <Textarea
          rows={2}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask your adaptive tutor for a hint or explanation..."
          className="text-xs resize-none flex-1 min-h-[52px]"
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              handleAsk();
            }
          }}
        />
        <Button type="submit" size="sm" disabled={asking || !question.trim()} className="self-end h-9 px-3">
          <Send className="h-3.5 w-3.5" />
        </Button>
      </form>
    </div>
  );
}
