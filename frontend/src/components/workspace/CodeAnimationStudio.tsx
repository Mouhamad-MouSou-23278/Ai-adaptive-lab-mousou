"use client";

/**
 * CodeAnimationStudio — Full-screen animated OOP/JDBC/SQL visualizer
 *
 * Renders a step-by-step pedagogical animation for Java OOP + PostgreSQL code:
 * - Class/Inheritance diagram (SVG, animated arrows)
 * - Heap memory panel (animated object boxes)
 * - Stack Frames panel
 * - SQL Pipeline blocks (horizontal stage flow)
 * - JDBC data-flow animation
 * - Bilingual narration (EN / AR / Bilingual)
 *
 * Uses only Tailwind v4 + inline SVG + CSS keyframes — zero external animation libs.
 */

import React, {
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import {
  VisualizerTraceResult,
  VisualizerStep,
  VisualizerAnimationHint,
} from "@/lib/adaptiveTypes";
import {
  X,
  ChevronLeft,
  ChevronRight,
  Play,
  Pause,
  Languages,
  Zap,
  Database,
  Layers,
  GitBranch,
  Terminal,
} from "lucide-react";

// ─────────────────────────── Props ───────────────────────────────────────────

interface CodeAnimationStudioProps {
  trace: VisualizerTraceResult | null;
  sourceFiles: Record<string, string>;
  activeFile: string | null;
  language: string;
  onClose: () => void;
  initialLang?: "en" | "ar" | "bilingual";
}

// ─────────────────────────── SQL Pipeline Stages ─────────────────────────────

const SQL_PIPELINE_STAGES = [
  { key: "FROM", label: "FROM\nTable Scan", icon: "🗂️" },
  { key: "JOIN", label: "JOIN\nMerge", icon: "🔗" },
  { key: "WHERE", label: "WHERE\nFilter", icon: "🔍" },
  { key: "GROUP BY", label: "GROUP BY\nAggregate", icon: "📊" },
  { key: "ORDER BY", label: "ORDER BY\nSort", icon: "⬆️" },
  { key: "SELECT", label: "SELECT\nProject", icon: "✅" },
];

const JDBC_PHASES = [
  { key: "getConnection", label: "getConnection()", color: "bg-blue-700" },
  { key: "prepareStatement", label: "prepareStatement(sql)", color: "bg-indigo-700" },
  { key: "setParam", label: "setString / setInt", color: "bg-violet-700" },
  { key: "executeUpdate", label: "executeUpdate()", color: "bg-purple-700" },
  { key: "executeQuery", label: "executeQuery()", color: "bg-fuchsia-700" },
  { key: "resultSet", label: "ResultSet.next()", color: "bg-pink-700" },
];

// ─────────────────────────── Helper: Class Diagram SVG ───────────────────────

function ClassDiagramSVG({ step }: { step: VisualizerStep }) {
  const chain = step.inheritance_chain;
  const node = step.class_diagram_node;

  if (!chain && !node) {
    return (
      <div className="flex flex-col items-center justify-center h-full text-slate-500 text-sm gap-2">
        <GitBranch size={36} className="opacity-40" />
        <span>No inheritance data for this step</span>
      </div>
    );
  }

  // Build class boxes from chain + node
  const classes: Array<{ name: string; parent?: string; impl?: string[]; isActive?: boolean }> = [];
  if (chain) {
    chain.forEach((c, i) => {
      classes.push({ name: c, parent: i > 0 ? chain[i - 1] : undefined, isActive: i === chain.length - 1 });
    });
  }
  if (node && !classes.find((c) => c.name === node.class)) {
    classes.push({
      name: node.class,
      parent: node.parent ?? undefined,
      impl: node.implements,
      isActive: true,
    });
  }
  if (node?.parent && !classes.find((c) => c.name === node.parent)) {
    classes.unshift({ name: node.parent });
  }
  (node?.implements ?? []).forEach((iface) => {
    if (!classes.find((c) => c.name === iface)) {
      classes.unshift({ name: iface, isActive: false });
    }
  });

  const BOX_W = 150;
  const BOX_H = 56;
  const GAP_X = 180;
  const IFACE_Y = 20;
  const PARENT_Y = 160;
  const CHILD_Y = 280;

  // Position: interfaces at top, parents in middle, children at bottom
  const posMap: Record<string, { x: number; y: number; isIface?: boolean }> = {};
  let ifaceX = 20;
  let parentX = 20;
  let childX = 20;

  classes.forEach((c) => {
    const hasChild = classes.some((x) => x.parent === c.name || (x.impl ?? []).includes(c.name));
    const isRoot = !c.parent && !(c.impl ?? []).length && hasChild;
    const isInterface = (node?.implements ?? []).includes(c.name);

    if (isInterface) {
      posMap[c.name] = { x: ifaceX, y: IFACE_Y, isIface: true };
      ifaceX += GAP_X;
    } else if (isRoot || (c.parent === undefined && !isInterface)) {
      posMap[c.name] = { x: parentX, y: PARENT_Y };
      parentX += GAP_X;
    } else {
      posMap[c.name] = { x: childX, y: CHILD_Y };
      childX += GAP_X;
    }
  });

  const svgW = Math.max(ifaceX, parentX, childX, 400);
  const svgH = 380;

  return (
    <svg
      viewBox={`0 0 ${svgW} ${svgH}`}
      className="w-full h-full"
      style={{ maxHeight: 340 }}
    >
      <defs>
        <marker id="arrow-solid" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto">
          <polygon points="0 0, 10 3.5, 0 7" fill="#6366f1" />
        </marker>
        <marker id="arrow-dashed" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto">
          <polygon points="0 0, 10 3.5, 0 7" fill="#8b5cf6" />
        </marker>
        <style>{`
          @keyframes pulseArrow { 0%,100% { opacity: 1; stroke-dashoffset: 0; } 50% { opacity: 0.5; stroke-dashoffset: 8; } }
          .anim-arrow { animation: pulseArrow 1.6s ease-in-out infinite; }
          @keyframes glowBox { 0%,100% { filter: drop-shadow(0 0 0px #6366f1); } 50% { filter: drop-shadow(0 0 8px #6366f1); } }
          .active-box { animation: glowBox 1.4s ease-in-out infinite; }
        `}</style>
      </defs>

      {/* Draw arrows */}
      {classes.map((c) => {
        const from = posMap[c.name];
        if (!from) return null;
        const arrows: React.ReactNode[] = [];

        if (c.parent && posMap[c.parent]) {
          const to = posMap[c.parent];
          arrows.push(
            <line
              key={`ext-${c.name}`}
              x1={from.x + BOX_W / 2}
              y1={from.y}
              x2={to.x + BOX_W / 2}
              y2={to.y + BOX_H}
              stroke="#6366f1"
              strokeWidth="2"
              markerEnd="url(#arrow-solid)"
              className="anim-arrow"
            />
          );
        }

        (c.impl ?? []).forEach((iface) => {
          if (posMap[iface]) {
            const to = posMap[iface];
            arrows.push(
              <line
                key={`impl-${c.name}-${iface}`}
                x1={from.x + BOX_W / 2}
                y1={from.y}
                x2={to.x + BOX_W / 2}
                y2={to.y + BOX_H}
                stroke="#8b5cf6"
                strokeWidth="2"
                strokeDasharray="6,4"
                markerEnd="url(#arrow-dashed)"
                className="anim-arrow"
              />
            );
          }
        });

        return arrows;
      })}

      {/* Draw class boxes */}
      {classes.map((c) => {
        const pos = posMap[c.name];
        if (!pos) return null;
        const isActive = c.isActive;
        const isIface = pos.isIface;
        return (
          <g key={c.name} className={isActive ? "active-box" : undefined}>
            <rect
              x={pos.x}
              y={pos.y}
              width={BOX_W}
              height={BOX_H}
              rx={8}
              fill={isIface ? "#1e1b4b" : isActive ? "#1e3a5f" : "#1e293b"}
              stroke={isIface ? "#8b5cf6" : isActive ? "#6366f1" : "#334155"}
              strokeWidth={isActive ? 2.5 : 1.5}
            />
            <text
              x={pos.x + BOX_W / 2}
              y={pos.y + (isIface ? 18 : 20)}
              textAnchor="middle"
              fill={isIface ? "#c4b5fd" : isActive ? "#93c5fd" : "#94a3b8"}
              fontSize={isIface ? 9 : 10}
              fontStyle={isIface ? "italic" : "normal"}
            >
              {isIface ? "«interface»" : "class"}
            </text>
            <text
              x={pos.x + BOX_W / 2}
              y={pos.y + (isIface ? 36 : 38)}
              textAnchor="middle"
              fill={isActive ? "#e2e8f0" : "#cbd5e1"}
              fontSize={13}
              fontWeight={isActive ? "bold" : "normal"}
            >
              {c.name}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

// ─────────────────────────── Helper: Heap Panel ───────────────────────────────

function HeapPanel({ step, prevStep }: { step: VisualizerStep; prevStep?: VisualizerStep }) {
  const prevIds = new Set((prevStep?.heap_objects ?? []).map((o) => o.id));

  if (!step.heap_objects.length) {
    return (
      <div className="flex flex-col items-center justify-center h-full text-slate-500 text-sm gap-2">
        <Layers size={32} className="opacity-40" />
        <span>No heap objects allocated yet</span>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3 overflow-y-auto h-full pr-1">
      {step.heap_objects.map((obj) => {
        const isNew = !prevIds.has(obj.id);
        return (
          <div
            key={obj.id}
            className={`rounded-lg border p-3 transition-all duration-500 ${
              isNew
                ? "border-yellow-400 bg-yellow-950/40 scale-100 animate-[fadeInScale_0.4s_ease-out]"
                : "border-slate-600 bg-slate-800/60"
            }`}
            style={isNew ? { animation: "fadeInScale 0.4s ease-out" } : undefined}
          >
            <div className="flex items-center gap-2 mb-2">
              <span className="text-xs font-mono text-slate-400">@{obj.id}</span>
              <span className="text-sm font-bold text-cyan-300">{obj.type}</span>
              {isNew && (
                <span className="ml-auto text-xs bg-yellow-500 text-black px-1.5 py-0.5 rounded font-semibold">
                  NEW
                </span>
              )}
            </div>
            <div className="flex flex-col gap-1">
              {Object.entries(obj.fields).map(([k, v]) => (
                <div key={k} className="flex justify-between text-xs font-mono">
                  <span className="text-slate-400">{k}:</span>
                  <span className="text-emerald-300 max-w-[120px] truncate">
                    {String(v)}
                  </span>
                </div>
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}

// ─────────────────────────── Helper: Stack Panel ──────────────────────────────

function StackPanel({ step }: { step: VisualizerStep }) {
  if (!step.stack_frames.length) {
    return (
      <div className="flex flex-col items-center justify-center h-full text-slate-500 text-sm">
        Empty stack
      </div>
    );
  }
  return (
    <div className="flex flex-col-reverse gap-2 overflow-y-auto h-full">
      {step.stack_frames.map((f, i) => (
        <div
          key={i}
          className={`rounded-lg border p-3 ${
            i === step.stack_frames.length - 1
              ? "border-indigo-500 bg-indigo-950/40"
              : "border-slate-700 bg-slate-800/40"
          }`}
        >
          <div className="text-xs font-bold text-indigo-300 mb-2 font-mono">{f.frame}</div>
          <div className="flex flex-col gap-1">
            {Object.entries(f.locals).map(([k, v]) => (
              <div key={k} className="flex justify-between text-xs font-mono">
                <span className="text-slate-400">{k}:</span>
                <span
                  className={`max-w-[120px] truncate ${
                    String(v).startsWith("ref->") ? "text-yellow-300" : "text-slate-200"
                  }`}
                >
                  {String(v)}
                </span>
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

// ─────────────────────────── Helper: SQL Pipeline ─────────────────────────────

function SqlPipelinePanel({ step }: { step: VisualizerStep }) {
  const activeClauses = new Set<string>();
  if (step.sql_stage?.clause) activeClauses.add(step.sql_stage.clause.toUpperCase());
  if (step.action === "table_scan") activeClauses.add("FROM");
  if (step.action === "join") activeClauses.add("JOIN");
  if (step.action === "filter") activeClauses.add("WHERE");
  if (step.action === "aggregate") activeClauses.add("GROUP BY");
  if (step.action === "sort") activeClauses.add("ORDER BY");
  if (step.action === "project_result") activeClauses.add("SELECT");

  return (
    <div className="flex flex-col h-full">
      {/* Stage blocks */}
      <div className="flex flex-wrap gap-2 items-center justify-center py-4">
        {SQL_PIPELINE_STAGES.map((s, i) => {
          const active = activeClauses.has(s.key);
          return (
            <React.Fragment key={s.key}>
              <div
                className={`flex flex-col items-center gap-1 rounded-xl px-4 py-3 border transition-all duration-500 ${
                  active
                    ? "border-cyan-400 bg-cyan-950/60 scale-110 shadow-[0_0_16px_rgba(34,211,238,0.4)]"
                    : "border-slate-700 bg-slate-800/40 scale-100"
                }`}
              >
                <span className="text-2xl">{s.icon}</span>
                <span className={`text-xs font-bold text-center whitespace-pre ${active ? "text-cyan-200" : "text-slate-400"}`}>
                  {s.label}
                </span>
              </div>
              {i < SQL_PIPELINE_STAGES.length - 1 && (
                <svg width="24" height="24" viewBox="0 0 24 24" className="shrink-0">
                  <path
                    d="M5 12h14M14 7l5 5-5 5"
                    stroke={active ? "#22d3ee" : "#475569"}
                    strokeWidth="2"
                    fill="none"
                    strokeLinecap="round"
                  />
                </svg>
              )}
            </React.Fragment>
          );
        })}
      </div>

      {/* Row preview */}
      {step.sql_stage?.rows && step.sql_stage.rows.length > 0 && (
        <div className="mt-2 overflow-auto max-h-40 rounded-lg border border-slate-700 bg-slate-900/60 text-xs">
          <table className="w-full">
            <thead>
              <tr>
                {step.sql_stage.columns?.map((col) => (
                  <th key={col} className="px-3 py-1.5 text-left text-slate-400 border-b border-slate-700">
                    {col}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {step.sql_stage.rows.slice(0, 5).map((row, ri) => (
                <tr key={ri} className="border-t border-slate-800 hover:bg-slate-800/60">
                  {step.sql_stage!.columns?.map((col) => (
                    <td key={col} className="px-3 py-1 text-slate-200 font-mono">
                      {String(row[col] ?? "")}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {step.sql_stage?.detail && (
        <div className="mt-2 text-xs text-cyan-300 font-mono bg-cyan-950/30 rounded p-2">
          {step.sql_stage.clause}: <span className="text-slate-200">{step.sql_stage.detail}</span>
        </div>
      )}
    </div>
  );
}

// ─────────────────────────── Helper: JDBC Flow ───────────────────────────────

function JdbcFlowPanel({ step }: { step: VisualizerStep }) {
  const activePhase = step.jdbc_flow?.phase;

  return (
    <div className="flex flex-col h-full">
      {/* Java → DB flow */}
      <div className="flex items-stretch gap-0 mb-4 overflow-x-auto py-2">
        {/* Java side */}
        <div className="flex flex-col items-center justify-center bg-blue-950 border border-blue-700 rounded-l-xl px-4 py-3 min-w-[80px]">
          <span className="text-2xl">☕</span>
          <span className="text-xs text-blue-300 mt-1 font-bold">Java</span>
        </div>

        {/* Phase boxes */}
        {JDBC_PHASES.map((ph) => {
          const active = ph.key === activePhase;
          return (
            <React.Fragment key={ph.key}>
              <div className="flex items-center px-1">
                <svg width="20" height="12" viewBox="0 0 20 12">
                  <path d="M0 6h16M12 2l4 4-4 4" stroke={active ? "#a78bfa" : "#334155"} strokeWidth="2" fill="none" />
                </svg>
              </div>
              <div
                className={`flex flex-col items-center justify-center px-3 py-2 border transition-all duration-500 min-w-[90px] ${ph.color}/30 ${
                  active
                    ? `border-purple-400 ${ph.color}/60 shadow-[0_0_12px_rgba(167,139,250,0.5)] scale-105`
                    : "border-slate-700 scale-100"
                }`}
              >
                <span className={`text-xs font-bold text-center ${active ? "text-purple-200" : "text-slate-400"}`}>
                  {ph.label}
                </span>
              </div>
            </React.Fragment>
          );
        })}

        {/* DB side */}
        <div className="flex items-center px-1">
          <svg width="20" height="12" viewBox="0 0 20 12">
            <path d="M0 6h16M12 2l4 4-4 4" stroke="#334155" strokeWidth="2" fill="none" />
          </svg>
        </div>
        <div className="flex flex-col items-center justify-center bg-emerald-950 border border-emerald-700 rounded-r-xl px-4 py-3 min-w-[80px]">
          <Database size={24} className="text-emerald-400" />
          <span className="text-xs text-emerald-300 mt-1 font-bold">PostgreSQL</span>
        </div>
      </div>

      {/* Detail */}
      {step.jdbc_flow && (
        <div className="mt-2 rounded-lg bg-slate-900 border border-slate-700 p-3 text-xs font-mono space-y-1">
          <div className="text-purple-300 font-bold">{step.jdbc_flow.phase}</div>
          {step.jdbc_flow.sql && (
            <div className="text-cyan-200 whitespace-pre-wrap">{step.jdbc_flow.sql}</div>
          )}
          {step.jdbc_flow.params && Object.keys(step.jdbc_flow.params).length > 0 && (
            <div className="text-yellow-300">
              params: {JSON.stringify(step.jdbc_flow.params)}
            </div>
          )}
          {step.jdbc_flow.rows_affected != null && (
            <div className="text-emerald-300">rows affected: {step.jdbc_flow.rows_affected}</div>
          )}
        </div>
      )}
    </div>
  );
}

// ─────────────────────────── Helper: Code Panel ───────────────────────────────

function CodePanel({
  sourceFiles,
  activeFile,
  activeLine,
}: {
  sourceFiles: Record<string, string>;
  activeFile: string | null;
  activeLine: number;
}) {
  const lineRef = useRef<HTMLDivElement>(null);
  const file = activeFile ?? Object.keys(sourceFiles)[0] ?? "";
  const src = sourceFiles[file] ?? "";
  const lines = src.split("\n");

  useEffect(() => {
    lineRef.current?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [activeLine]);

  return (
    <div className="flex flex-col h-full overflow-hidden">
      {/* File tabs */}
      {Object.keys(sourceFiles).length > 0 && (
        <div className="flex gap-1 mb-2 overflow-x-auto pb-1">
          {Object.keys(sourceFiles).map((fname) => (
            <span
              key={fname}
              className={`text-xs px-2 py-1 rounded font-mono whitespace-nowrap ${
                fname === file
                  ? "bg-indigo-700 text-white"
                  : "bg-slate-800 text-slate-400"
              }`}
            >
              {fname}
            </span>
          ))}
        </div>
      )}

      <div className="flex-1 overflow-y-auto rounded-lg bg-slate-900 border border-slate-700 text-xs font-mono">
        <pre className="p-0">
          {lines.map((ln, i) => {
            const lineNum = i + 1;
            const isActive = lineNum === activeLine;
            return (
              <div
                key={i}
                ref={isActive ? lineRef : undefined}
                className={`flex gap-3 px-3 py-0.5 transition-colors duration-300 ${
                  isActive
                    ? "bg-indigo-700/40 border-l-2 border-indigo-400"
                    : "hover:bg-slate-800/40"
                }`}
              >
                <span className="text-slate-600 select-none w-6 text-right shrink-0">
                  {lineNum}
                </span>
                <span className={isActive ? "text-white" : "text-slate-300"}>{ln}</span>
              </div>
            );
          })}
        </pre>
      </div>
    </div>
  );
}

// ─────────────────────────── Main Component ──────────────────────────────────

type LangMode = "en" | "ar" | "bilingual";

function getAnimPanel(hint: VisualizerAnimationHint, step: VisualizerStep): "class" | "heap" | "stack" | "sql" | "jdbc" {
  if (hint === "inheritance_arrow") return "class";
  if (hint === "new_object") return "heap";
  if (hint === "sql_pipeline") return "sql";
  if (hint === "jdbc_bind") return "jdbc";
  if (step.sql_stage) return "sql";
  if (step.jdbc_flow) return "jdbc";
  if (step.inheritance_chain || step.class_diagram_node) return "class";
  if (step.heap_objects.length > 0) return "heap";
  return "stack";
}

export default function CodeAnimationStudio({
  trace,
  sourceFiles,
  activeFile,
  language,
  onClose,
  initialLang = "bilingual",
}: CodeAnimationStudioProps) {
  const [currentStep, setCurrentStep] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1500); // ms per step
  const [langMode, setLangMode] = useState<LangMode>(initialLang);
  const [activePanel, setActivePanel] = useState<"class" | "heap" | "stack" | "sql" | "jdbc" | null>(null);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const steps = trace?.steps ?? [];
  const step: VisualizerStep | undefined = steps[currentStep];
  const prevStep: VisualizerStep | undefined = steps[currentStep - 1];

  // Auto-detect best panel for current step
  const resolvedPanel = activePanel ?? (step ? getAnimPanel(step.animation_hint ?? null, step) : "heap");

  // Auto-play
  useEffect(() => {
    if (playing) {
      intervalRef.current = setInterval(() => {
        setCurrentStep((s) => {
          if (s >= steps.length - 1) {
            setPlaying(false);
            return s;
          }
          return s + 1;
        });
      }, speed);
    }
    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current);
    };
  }, [playing, speed, steps.length]);

  const goTo = useCallback(
    (n: number) => {
      setCurrentStep(Math.max(0, Math.min(n, steps.length - 1)));
    },
    [steps.length]
  );

  const cycleLang = () => {
    setLangMode((m) => (m === "en" ? "ar" : m === "ar" ? "bilingual" : "en"));
  };

  if (!trace) return null;

  const title =
    langMode === "en"
      ? step?.title_en ?? ""
      : langMode === "ar"
      ? step?.title_ar ?? ""
      : `${step?.title_en ?? ""} · ${step?.title_ar ?? ""}`;

  const explanation =
    langMode === "en"
      ? step?.explanation_en ?? ""
      : langMode === "ar"
      ? step?.explanation_ar ?? ""
      : step
      ? `${step.explanation_en}\n\n${step.explanation_ar}`
      : "";

  const panelButtons: Array<{ id: "class" | "heap" | "stack" | "sql" | "jdbc"; label: string; icon: React.ReactNode }> = [
    { id: "class", label: "Class Diagram", icon: <GitBranch size={14} /> },
    { id: "heap", label: "Heap", icon: <Layers size={14} /> },
    { id: "stack", label: "Stack", icon: <Zap size={14} /> },
    { id: "sql", label: "SQL Pipeline", icon: <Terminal size={14} /> },
    { id: "jdbc", label: "JDBC Flow", icon: <Database size={14} /> },
  ];

  return (
    <div
      className="fixed inset-0 z-50 flex flex-col bg-slate-950/97 backdrop-blur-md"
      style={{ fontFamily: "'Inter', 'Segoe UI', sans-serif" }}
      dir={langMode === "ar" ? "rtl" : "ltr"}
    >
      {/* ── Header ── */}
      <div className="flex items-center gap-3 px-5 py-3 border-b border-slate-800 bg-slate-900/80 shrink-0">
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 rounded-lg bg-indigo-600 flex items-center justify-center">
            <Zap size={18} className="text-white" />
          </div>
          <div>
            <div className="text-sm font-bold text-white">Code Animation Studio</div>
            <div className="text-xs text-slate-400">
              {language.toUpperCase()} · {trace.trace_source} · {steps.length} steps
            </div>
          </div>
        </div>

        <div className="flex-1" />

        {/* Panel selector */}
        <div className="flex gap-1">
          {panelButtons.map((pb) => (
            <button
              key={pb.id}
              onClick={() => setActivePanel(pb.id)}
              className={`flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                resolvedPanel === pb.id
                  ? "bg-indigo-600 text-white"
                  : "bg-slate-800 text-slate-400 hover:bg-slate-700 hover:text-slate-200"
              }`}
              title={pb.label}
            >
              {pb.icon}
              <span className="hidden sm:inline">{pb.label}</span>
            </button>
          ))}
        </div>

        {/* Language toggle */}
        <button
          onClick={cycleLang}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-medium transition-colors"
        >
          <Languages size={14} />
          {langMode === "en" ? "EN" : langMode === "ar" ? "AR" : "EN+AR"}
        </button>

        <button
          onClick={onClose}
          className="p-2 rounded-lg bg-slate-800 hover:bg-red-900/50 text-slate-400 hover:text-red-300 transition-colors"
        >
          <X size={18} />
        </button>
      </div>

      {/* ── Main content ── */}
      <div className="flex-1 flex overflow-hidden">
        {/* Left: Code panel */}
        <div className="w-[32%] border-r border-slate-800 p-4 overflow-hidden flex flex-col">
          <div className="text-xs font-semibold text-slate-400 mb-2 uppercase tracking-wider">Source Code</div>
          <div className="flex-1 overflow-hidden">
            <CodePanel
              sourceFiles={sourceFiles}
              activeFile={activeFile}
              activeLine={step?.line ?? 0}
            />
          </div>
        </div>

        {/* Center: Animation canvas */}
        <div className="flex-1 flex flex-col p-4 overflow-hidden">
          <div className="text-xs font-semibold text-slate-400 mb-2 uppercase tracking-wider">
            {panelButtons.find((p) => p.id === resolvedPanel)?.label ?? "Animation"}
          </div>
          <div className="flex-1 overflow-hidden">
            {step ? (
              resolvedPanel === "class" ? (
                <ClassDiagramSVG step={step} />
              ) : resolvedPanel === "heap" ? (
                <HeapPanel step={step} prevStep={prevStep} />
              ) : resolvedPanel === "stack" ? (
                <StackPanel step={step} />
              ) : resolvedPanel === "sql" ? (
                <SqlPipelinePanel step={step} />
              ) : (
                <JdbcFlowPanel step={step} />
              )
            ) : (
              <div className="flex items-center justify-center h-full text-slate-500 text-sm">
                {trace.error ? (
                  <div className="text-red-400 text-center">
                    <div className="text-lg mb-1">⚠️ Trace Error</div>
                    <div className="text-xs font-mono max-w-sm">{trace.error}</div>
                  </div>
                ) : (
                  <span>No steps available</span>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Right: Narration panel */}
        <div className="w-[26%] border-l border-slate-800 p-4 flex flex-col overflow-hidden">
          <div className="text-xs font-semibold text-slate-400 mb-2 uppercase tracking-wider">
            Step {step ? currentStep + 1 : "—"} / {steps.length}
          </div>

          {step && (
            <>
              {/* Action badge */}
              <div className="flex items-center gap-2 mb-3">
                <span
                  className={`text-xs px-2 py-0.5 rounded-full font-semibold uppercase tracking-wide ${
                    step.action === "allocate"
                      ? "bg-yellow-600/30 text-yellow-300"
                      : step.action === "sql_bind" || step.action === "project_result"
                      ? "bg-cyan-600/30 text-cyan-300"
                      : step.action === "output"
                      ? "bg-emerald-600/30 text-emerald-300"
                      : step.action === "loop"
                      ? "bg-orange-600/30 text-orange-300"
                      : step.action === "return"
                      ? "bg-red-600/30 text-red-300"
                      : "bg-indigo-600/30 text-indigo-300"
                  }`}
                >
                  {step.action}
                </span>
                <span className="text-xs text-slate-500">line {step.line}</span>
              </div>

              {/* Title */}
              <div
                className={`text-sm font-semibold text-white mb-3 leading-snug ${langMode === "ar" ? "text-right" : ""}`}
              >
                {title}
              </div>

              {/* Explanation */}
              <div
                className={`text-xs text-slate-300 leading-relaxed flex-1 overflow-y-auto ${
                  langMode === "ar" ? "text-right" : ""
                }`}
                style={{ whiteSpace: "pre-line" }}
              >
                {explanation}
              </div>

              {/* stdout */}
              {step.stdout && (
                <div className="mt-3 rounded-lg bg-black border border-slate-700 p-2 text-xs font-mono text-emerald-400 max-h-24 overflow-y-auto">
                  <div className="text-slate-500 text-[10px] mb-1">stdout</div>
                  {step.stdout}
                </div>
              )}
            </>
          )}
        </div>
      </div>

      {/* ── Controls ── */}
      <div className="shrink-0 border-t border-slate-800 bg-slate-900/80 px-5 py-3">
        <div className="flex items-center gap-4">
          {/* Prev */}
          <button
            onClick={() => { goTo(currentStep - 1); setPlaying(false); }}
            disabled={currentStep === 0}
            className="p-2 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-30 disabled:cursor-not-allowed transition-colors text-slate-200"
          >
            <ChevronLeft size={18} />
          </button>

          {/* Play/Pause */}
          <button
            onClick={() => setPlaying((p) => !p)}
            disabled={steps.length === 0}
            className={`p-2 rounded-lg transition-colors text-white ${
              playing ? "bg-orange-600 hover:bg-orange-500" : "bg-indigo-600 hover:bg-indigo-500"
            } disabled:opacity-30`}
          >
            {playing ? <Pause size={18} /> : <Play size={18} />}
          </button>

          {/* Next */}
          <button
            onClick={() => { goTo(currentStep + 1); setPlaying(false); }}
            disabled={currentStep >= steps.length - 1}
            className="p-2 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-30 disabled:cursor-not-allowed transition-colors text-slate-200"
          >
            <ChevronRight size={18} />
          </button>

          {/* Progress bar */}
          <div className="flex-1 relative h-2 rounded-full bg-slate-800 cursor-pointer"
            onClick={(e) => {
              const rect = e.currentTarget.getBoundingClientRect();
              const pct = (e.clientX - rect.left) / rect.width;
              goTo(Math.round(pct * (steps.length - 1)));
              setPlaying(false);
            }}
          >
            <div
              className="h-2 rounded-full bg-indigo-500 transition-all duration-300"
              style={{ width: steps.length > 1 ? `${(currentStep / (steps.length - 1)) * 100}%` : "0%" }}
            />
          </div>

          {/* Speed */}
          <select
            value={speed}
            onChange={(e) => setSpeed(Number(e.target.value))}
            className="bg-slate-800 text-slate-300 text-xs rounded-lg px-2 py-1.5 border border-slate-700 focus:outline-none cursor-pointer"
          >
            <option value={3000}>0.5×</option>
            <option value={1500}>1×</option>
            <option value={800}>2×</option>
            <option value={400}>4×</option>
          </select>

          <span className="text-xs text-slate-500 font-mono whitespace-nowrap">
            {currentStep + 1} / {steps.length || 1}
          </span>
        </div>
      </div>

      {/* Keyframe styles */}
      <style>{`
        @keyframes fadeInScale {
          from { opacity: 0; transform: scale(0.85); }
          to   { opacity: 1; transform: scale(1); }
        }
      `}</style>
    </div>
  );
}
