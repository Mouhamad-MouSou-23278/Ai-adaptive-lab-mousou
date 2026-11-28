"use client";

import { useEffect, useState } from "react";
import {
  Box,
  Database,
  Layers,
  Pause,
  Play,
  RotateCcw,
  SkipBack,
  SkipForward,
  Sparkles,
  Terminal,
} from "lucide-react";
import { useThemeStore } from "@/lib/theme";
import type { VisualizerStep, VisualizerTraceResult } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

export type { VisualizerStep, VisualizerTraceResult };

export function CodeExecutionVisualizer({
  trace,
  onActiveLineChange,
}: {
  trace: VisualizerTraceResult | null;
  onActiveLineChange?: (line: number) => void;
}) {
  const { uiLang } = useThemeStore();
  const [stepIdx, setStepIdx] = useState(0);
  const [playing, setPlaying] = useState(false);

  const steps = trace?.steps || [];
  const safeIdx = Math.min(stepIdx, Math.max(0, steps.length - 1));
  const current = steps[safeIdx];

  useEffect(() => {
    if (current?.line && onActiveLineChange) {
      onActiveLineChange(current.line);
    }
  }, [current?.line, onActiveLineChange]);

  useEffect(() => {
    if (!playing || steps.length <= 1) return;
    const id = setInterval(() => {
      setStepIdx((prev) => {
        if (prev + 1 >= steps.length) {
          setPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, 1500);
    return () => clearInterval(id);
  }, [playing, steps.length]);

  if (!trace) {
    return (
      <div className="p-4 text-center text-xs space-y-2">
        <Sparkles className="h-7 w-7 mx-auto opacity-60" />
        <p className="font-semibold">Step-by-Step Execution Animator</p>
        <p style={{ color: "var(--text-muted)" }}>
          Click &ldquo;Animate Step-by-Step&rdquo; to inspect Stack Frames, Heap Objects, and PostgreSQL query stages live.
        </p>
      </div>
    );
  }

  if (steps.length === 0) {
    return (
      <div className="p-4 text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-lg m-3">
        {trace.error || "No executable steps captured."}
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3 p-3 text-xs">
      {/* Animation Controls */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border p-2.5 themed-muted">
        <div className="flex items-center gap-1.5">
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={() => {
              setPlaying(false);
              setStepIdx(0);
            }}
            className="h-7 w-7 p-0"
            title="Reset to Step 1"
          >
            <RotateCcw className="h-3.5 w-3.5" />
          </Button>
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={safeIdx === 0}
            onClick={() => {
              setPlaying(false);
              setStepIdx((s) => Math.max(0, s - 1));
            }}
            className="h-7 w-7 p-0"
            title="Previous Step"
          >
            <SkipBack className="h-3.5 w-3.5" />
          </Button>
          <Button
            type="button"
            size="sm"
            onClick={() => {
              if (safeIdx + 1 >= steps.length) setStepIdx(0);
              setPlaying((p) => !p);
            }}
            className="h-7 px-2.5 gap-1 text-[11px]"
          >
            {playing ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
            {playing ? "Pause" : "Animate"}
          </Button>
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={safeIdx + 1 >= steps.length}
            onClick={() => {
              setPlaying(false);
              setStepIdx((s) => Math.min(steps.length - 1, s + 1));
            }}
            className="h-7 w-7 p-0"
            title="Next Step"
          >
            <SkipForward className="h-3.5 w-3.5" />
          </Button>
        </div>

        <div className="flex items-center gap-2">
          <Badge variant="indigo">
            Step {safeIdx + 1} / {steps.length} · Line {current.line}
          </Badge>
          <Badge variant="outline" className="text-[10px]">
            {trace.trace_source}
          </Badge>
        </div>
      </div>

      {/* Scrubber Slider */}
      <input
        type="range"
        min={0}
        max={steps.length - 1}
        value={safeIdx}
        onChange={(e) => {
          setPlaying(false);
          setStepIdx(Number(e.target.value));
        }}
        className="w-full accent-emerald-600 cursor-pointer"
      />

      {/* Bilingual Step Narration */}
      <div className="rounded-xl border p-3 space-y-2 themed-surface">
        {(uiLang === "en" || uiLang === "bilingual") && (
          <div>
            <div className="font-bold text-sm">{current.title_en}</div>
            <p className="mt-0.5 leading-relaxed" style={{ color: "var(--text-muted)" }}>
              {current.explanation_en}
            </p>
          </div>
        )}
        {(uiLang === "ar" || uiLang === "bilingual") && (
          <div dir="rtl" className="border-t pt-2 font-sans" style={{ borderColor: "var(--border-subtle)" }}>
            <div className="font-bold text-sm">{current.title_ar}</div>
            <p className="mt-0.5 leading-relaxed" style={{ color: "var(--text-muted)" }}>
              {current.explanation_ar}
            </p>
          </div>
        )}
      </div>

      {/* Stack Frames & Heap Memory */}
      {(current.stack_frames.length > 0 || current.heap_objects.length > 0) && (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div className="rounded-xl border p-3 themed-surface space-y-2">
            <div className="flex items-center gap-1.5 font-bold uppercase text-[10px]" style={{ color: "var(--accent-primary)" }}>
              <Layers className="h-3.5 w-3.5" />
              Call Stack Frames
            </div>
            {current.stack_frames.map((sf, i) => (
              <div key={i} className="rounded-lg border p-2 themed-muted space-y-1">
                <div className="font-mono font-bold text-[11px]">{sf.frame}</div>
                <div className="grid grid-cols-2 gap-1 font-mono text-[11px]">
                  {Object.entries(sf.locals || {}).map(([k, v]) => (
                    <div key={k} className="flex justify-between rounded bg-black/5 px-1.5 py-0.5">
                      <span className="font-semibold">{k}</span>
                      <span className="truncate ml-2">{JSON.stringify(v)}</span>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>

          <div className="rounded-xl border p-3 themed-surface space-y-2">
            <div className="flex items-center gap-1.5 font-bold uppercase text-[10px]" style={{ color: "var(--accent-secondary)" }}>
              <Box className="h-3.5 w-3.5" />
              Heap Objects
            </div>
            {current.heap_objects.length === 0 ? (
              <p className="text-[11px] italic" style={{ color: "var(--text-muted)" }}>
                No heap objects allocated at this step.
              </p>
            ) : (
              current.heap_objects.map((obj, i) => (
                <div key={i} className="rounded-lg border border-cyan-300/60 bg-cyan-500/10 p-2 space-y-1">
                  <div className="font-mono font-bold text-[11px]">
                    {obj.type} <span className="opacity-70">@{obj.id}</span>
                  </div>
                  <div className="font-mono text-[11px] space-y-0.5">
                    {Object.entries(obj.fields || {}).map(([fk, fv]) => (
                      <div key={fk} className="flex justify-between">
                        <span>{fk}:</span>
                        <span className="font-semibold">{JSON.stringify(fv)}</span>
                      </div>
                    ))}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* PostgreSQL Relational Stage Table */}
      {current.sql_stage && (
        <div className="rounded-xl border p-3 themed-surface space-y-2">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-1.5 font-bold text-[11px]">
              <Database className="h-3.5 w-3.5 text-cyan-600" />
              SQL Pipeline Stage: {current.sql_stage.clause}
            </span>
            <code className="text-[10px] font-mono opacity-80">{current.sql_stage.detail}</code>
          </div>
          {current.sql_stage.rows.length > 0 && (
            <div className="overflow-x-auto rounded-lg border">
              <table className="w-full text-left font-mono text-[11px]">
                <thead className="themed-muted">
                  <tr>
                    {current.sql_stage.columns.map((c) => (
                      <th key={c} className="px-2 py-1 border-b">{c}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {current.sql_stage.rows.map((r, ri) => (
                    <tr key={ri} className="border-b last:border-0">
                      {current.sql_stage!.columns.map((c) => (
                        <td key={c} className="px-2 py-1">
                          {String(r[c] ?? "")}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Live Stdout at this Step */}
      {current.stdout && (
        <div className="rounded-xl bg-slate-950 text-emerald-300 p-2.5 font-mono text-[11px]">
          <div className="flex items-center gap-1 text-[10px] text-slate-400 mb-1">
            <Terminal className="h-3 w-3" /> Console Output up to Step {safeIdx + 1}
          </div>
          <pre className="whitespace-pre-wrap">{current.stdout}</pre>
        </div>
      )}
    </div>
  );
}
