"use client";

import { useEffect, useRef, useState } from "react";
import {
  Activity,
  AlertCircle,
  Database,
  Play,
  Send,
  Sparkles,
  Square,
  Terminal,
  Wrench,
  Wifi,
  WifiOff,
} from "lucide-react";
import { DBState, SQLStatementResult, VisualizerTraceResult } from "@/lib/api";
import { Diagnostic } from "@/lib/websocket";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { DatabasePanel } from "./DatabasePanel";
import { CodeExecutionVisualizer } from "./CodeExecutionVisualizer";

type PanelTab = "stdout" | "stderr" | "diagnostics" | "database" | "visualizer" | "status";

interface ExecutionPanelProps {
  wsConnected: boolean;
  isRunning: boolean;
  status: string;
  stdout: string;
  stderr: string;
  diagnostics: Diagnostic[];
  exitCode: number | null;
  stdinRequired: boolean;
  startFile: string;
  activeFile: string | null;
  databaseEnabled: boolean;
  dbState: DBState | null;
  sqlResults: SQLStatementResult[];
  sqlError: string | null;
  lastSqlDurationMs: number | null;
  lastSqlFilename: string | null;
  aiExplanation: string | null;
  explaining: boolean;
  autoFixing: boolean;
  visualTrace?: VisualizerTraceResult | null;
  tracingVisual?: boolean;
  onRunStartFile: () => void;
  onRunActiveFile: () => void;
  onTraceVisual?: () => void;
  onJumpToLine?: (line: number) => void;
  onCancel: () => void;
  onSendStdin: (data: string) => void;
  onRunSql: (sql: string) => void;
  onRefreshDb: () => void;
  onResetDb: () => Promise<void>;
  onSelectDiagnostic: (d: Diagnostic) => void;
  onExplainDiagnostics: () => void;
  onAutoFix: () => void;
  forcedTab?: PanelTab | null;
  onTabChange?: () => void;
}

export function ExecutionPanel({
  wsConnected,
  isRunning,
  status,
  stdout,
  stderr,
  diagnostics,
  exitCode,
  stdinRequired,
  startFile,
  activeFile,
  databaseEnabled,
  dbState,
  sqlResults,
  sqlError,
  lastSqlDurationMs,
  lastSqlFilename,
  aiExplanation,
  explaining,
  autoFixing,
  visualTrace = null,
  tracingVisual = false,
  onRunStartFile,
  onRunActiveFile,
  onTraceVisual,
  onJumpToLine,
  onCancel,
  onSendStdin,
  onRunSql,
  onRefreshDb,
  onResetDb,
  onSelectDiagnostic,
  onExplainDiagnostics,
  onAutoFix,
  forcedTab,
  onTabChange,
}: ExecutionPanelProps) {
  const [manualTab, setManualTab] = useState<PanelTab | null>(null);
  const [stdinText, setStdinText] = useState("");
  const outputEndRef = useRef<HTMLDivElement | null>(null);

  const tab: PanelTab =
    forcedTab ??
    manualTab ??
    (diagnostics.length > 0 && status === "failed"
      ? "diagnostics"
      : activeFile?.toLowerCase().endsWith(".sql") && sqlResults.length > 0 && databaseEnabled
      ? "database"
      : "stdout");

  const setTab = (next: PanelTab) => {
    setManualTab(next);
    onTabChange?.();
  };

  useEffect(() => {
    outputEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [stdout, stderr]);

  const handleStdinSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    onSendStdin(stdinText + "\n");
    setStdinText("");
  };

  const canRunActiveSeparately =
    activeFile &&
    activeFile !== startFile &&
    (activeFile.toLowerCase().endsWith(".sql") || activeFile.toLowerCase().endsWith(".java"));

  const hasAnyError =
    diagnostics.length > 0 ||
    !!sqlError ||
    status === "failed" ||
    (exitCode !== null && exitCode !== 0) ||
    stderr.trim().length > 0;

  return (
    <div className="flex h-full flex-col border-l border-slate-200 bg-white">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50/70 px-3 py-2">
        <div className="flex items-center gap-2">
          <span
            className="flex items-center gap-1 text-[11px] font-medium text-slate-500"
            title={wsConnected ? "WebSocket Gateway Connected" : "Disconnected"}
          >
            {wsConnected ? (
              <Wifi className="h-3.5 w-3.5 text-emerald-600" />
            ) : (
              <WifiOff className="h-3.5 w-3.5 text-rose-500" />
            )}
          </span>
          <Badge
            variant={
              isRunning
                ? "warning"
                : status === "finished" && exitCode === 0
                ? "success"
                : status === "failed" || status === "timeout" || (exitCode !== null && exitCode !== 0)
                ? "destructive"
                : "outline"
            }
          >
            {status || "idle"}
          </Badge>
          {exitCode !== null && (
            <span className="text-[11px] font-mono text-slate-500">exit={exitCode}</span>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          {hasAnyError && !isRunning && (
            <Button
              type="button"
              size="sm"
              variant="ai"
              onClick={onAutoFix}
              disabled={autoFixing}
              className="h-8 px-2.5 text-xs gap-1"
              title="Read compiler diagnostics, CLI stderr, and SQL errors to propose a fix"
            >
              <Wrench className="h-3.5 w-3.5" />
              {autoFixing ? "Fixing..." : "Auto-Fix"}
            </Button>
          )}

          {!isRunning ? (
            <>
              {onTraceVisual && (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    setManualTab("visualizer");
                    onTraceVisual();
                  }}
                  disabled={tracingVisual || !activeFile}
                  className="h-8 gap-1 px-2.5 text-xs"
                  title="Animate execution step-by-step (Stack, Heap & SQL pipeline)"
                >
                  <Sparkles className="h-3.5 w-3.5 text-amber-500" />
                  {tracingVisual ? "Tracing..." : "Animate"}
                </Button>
              )}
              {canRunActiveSeparately && (
                <Button
                  type="button"
                  variant={activeFile?.toLowerCase().endsWith(".sql") ? "teal" : "outline"}
                  size="sm"
                  onClick={() => {
                    if (activeFile?.toLowerCase().endsWith(".sql") && databaseEnabled) {
                      setManualTab("database");
                    } else {
                      setManualTab(null);
                    }
                    onRunActiveFile();
                  }}
                  disabled={!wsConnected}
                  className="h-8 gap-1 px-2.5 text-xs"
                >
                  <Play className="h-3 w-3" />
                  Run {activeFile}
                </Button>
              )}
              <Button
                type="button"
                variant="success"
                size="sm"
                onClick={() => {
                  setManualTab(null);
                  onRunStartFile();
                }}
                disabled={!wsConnected}
                className="h-8 gap-1.5 px-3 text-xs"
              >
                <Play className="h-3.5 w-3.5" />
                Run {startFile}
              </Button>
            </>
          ) : (
            <Button variant="destructive" size="sm" onClick={onCancel} className="h-8 gap-1.5">
              <Square className="h-3.5 w-3.5" />
              Stop
            </Button>
          )}
        </div>
      </div>

      {/* Tabs */}
      <div className="flex overflow-x-auto border-b border-slate-200 bg-slate-50 text-xs">
        <button
          type="button"
          onClick={() => setTab("stdout")}
          className={`flex shrink-0 items-center gap-1.5 px-3 py-2 font-medium cursor-pointer ${
            tab === "stdout"
              ? "border-b-2 border-indigo-600 bg-white text-indigo-700"
              : "text-slate-500 hover:text-slate-800"
          }`}
        >
          <Terminal className="h-3.5 w-3.5" />
          Output
        </button>

        {databaseEnabled && (
          <button
            type="button"
            onClick={() => setTab("database")}
            className={`flex shrink-0 items-center gap-1.5 px-3 py-2 font-medium cursor-pointer ${
              tab === "database"
                ? "border-b-2 border-cyan-600 bg-white text-cyan-700"
                : "text-slate-500 hover:text-slate-800"
            }`}
          >
            <Database className="h-3.5 w-3.5" />
            PostgreSQL ({dbState?.tables?.length || 0})
          </button>
        )}

        <button
          type="button"
          onClick={() => setTab("stderr")}
          className={`flex shrink-0 items-center gap-1.5 px-3 py-2 font-medium cursor-pointer ${
            tab === "stderr"
              ? "border-b-2 border-rose-600 bg-white text-rose-700"
              : "text-slate-500 hover:text-slate-800"
          }`}
        >
          Errors
          {stderr && <span className="h-1.5 w-1.5 rounded-full bg-rose-500" />}
        </button>

        <button
          type="button"
          onClick={() => setTab("diagnostics")}
          className={`flex shrink-0 items-center gap-1.5 px-3 py-2 font-medium cursor-pointer ${
            tab === "diagnostics"
              ? "border-b-2 border-amber-600 bg-white text-amber-700"
              : "text-slate-500 hover:text-slate-800"
          }`}
        >
          <AlertCircle className="h-3.5 w-3.5" />
          Diagnostics ({diagnostics.length})
        </button>

        <button
          type="button"
          onClick={() => setTab("visualizer")}
          className={`flex shrink-0 items-center gap-1.5 px-3 py-2 font-medium cursor-pointer ${
            tab === "visualizer"
              ? "border-b-2 border-emerald-600 bg-white text-emerald-700"
              : "text-slate-500 hover:text-slate-800"
          }`}
        >
          <Sparkles className="h-3.5 w-3.5" />
          Visual Trace
        </button>

        <button
          type="button"
          onClick={() => setTab("status")}
          className={`flex shrink-0 items-center gap-1.5 px-3 py-2 font-medium cursor-pointer ${
            tab === "status"
              ? "border-b-2 border-indigo-600 bg-white text-indigo-700"
              : "text-slate-500 hover:text-slate-800"
          }`}
        >
          <Activity className="h-3.5 w-3.5" />
          Sandbox
        </button>
      </div>

      {/* Tab Content */}
      {tab === "database" && databaseEnabled ? (
        <div className="flex-1 overflow-hidden">
          <DatabasePanel
            dbState={dbState}
            sqlResults={sqlResults}
            sqlError={sqlError}
            lastSqlDurationMs={lastSqlDurationMs}
            lastSqlFilename={lastSqlFilename}
            wsConnected={wsConnected}
            onRunSql={onRunSql}
            onRefreshDb={onRefreshDb}
            onResetDb={onResetDb}
          />
        </div>
      ) : tab === "visualizer" ? (
        <div className="flex-1 overflow-y-auto themed-canvas">
          <div className="flex items-center justify-between border-b px-3 py-2 themed-surface">
            <span className="text-xs font-semibold">
              Step-by-Step Stack, Heap &amp; SQL Animator
            </span>
            {onTraceVisual && (
              <Button
                type="button"
                size="sm"
                onClick={onTraceVisual}
                disabled={tracingVisual || !activeFile}
                className="h-7 gap-1 text-[11px]"
              >
                <Sparkles className="h-3 w-3" />
                {tracingVisual ? "Tracing..." : "Animate Step-by-Step"}
              </Button>
            )}
          </div>
          <CodeExecutionVisualizer
            key={visualTrace?.steps?.length ? `${visualTrace.language}-${visualTrace.steps[0]?.title_en}` : "empty"}
            trace={visualTrace}
            onActiveLineChange={onJumpToLine}
          />
        </div>
      ) : (
        <div className="flex-1 overflow-auto bg-[#0b1120] p-3 font-mono text-xs text-slate-100">
          {tab === "stdout" && (
            <div>
              <pre className="whitespace-pre-wrap break-words leading-relaxed">
                {stdout ||
                  (isRunning
                    ? "Running inside isolated container...\n"
                    : "Click Run to execute inside an isolated Docker sandbox.")}
              </pre>
              {stderr && (
                <pre className="mt-2 whitespace-pre-wrap break-words text-rose-400">{stderr}</pre>
              )}
              <div ref={outputEndRef} />
            </div>
          )}

          {tab === "stderr" && (
            <pre className="whitespace-pre-wrap break-words text-rose-400">
              {stderr || "No stderr output."}
            </pre>
          )}

          {tab === "diagnostics" && (
            <div className="space-y-2.5">
              {diagnostics.length === 0 ? (
                <p className="text-slate-400">No compiler diagnostics reported.</p>
              ) : (
                <>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-[11px] text-slate-400">
                      Authoritative compiler output (click to jump):
                    </span>
                    <div className="flex items-center gap-1.5">
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={onExplainDiagnostics}
                        disabled={explaining}
                        className="h-7 gap-1 text-[11px] bg-slate-900 text-slate-100 border-slate-700 hover:bg-slate-800"
                      >
                        <Sparkles className="h-3 w-3" />
                        {explaining ? "Explaining..." : "Explain"}
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant="ai"
                        onClick={onAutoFix}
                        disabled={autoFixing}
                        className="h-7 gap-1 text-[11px]"
                      >
                        <Wrench className="h-3 w-3" />
                        {autoFixing ? "Auto-Fixing..." : "Auto-Fix"}
                      </Button>
                    </div>
                  </div>

                  {diagnostics.map((d, idx) => (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => onSelectDiagnostic(d)}
                      className="w-full rounded-lg border border-rose-800/60 bg-rose-950/40 p-2.5 text-left hover:bg-rose-950/70 cursor-pointer"
                    >
                      <div className="font-semibold text-rose-300">
                        {d.file}
                        {d.line ? `:${d.line}` : ""}
                        {d.column ? `:${d.column}` : ""} ({d.severity})
                      </div>
                      <div className="mt-0.5 text-slate-200">{d.message}</div>
                    </button>
                  ))}

                  {aiExplanation && (
                    <div className="rounded-lg border border-indigo-700/60 bg-indigo-950/40 p-3 text-slate-200">
                      <div className="mb-1 text-[11px] font-semibold text-indigo-300">
                        AI Diagnostic Explanation (non-authoritative)
                      </div>
                      <div className="whitespace-pre-wrap text-xs leading-relaxed">
                        {aiExplanation}
                      </div>
                    </div>
                  )}
                </>
              )}
            </div>
          )}

          {tab === "status" && (
            <div className="space-y-2 text-slate-300">
              <div>WebSocket Gateway: {wsConnected ? "Connected" : "Disconnected"}</div>
              <div>Execution Status: {status || "idle"}</div>
              <div>Exit Code: {exitCode !== null ? exitCode : "N/A"}</div>
              <div>Interactive Stdin: {stdinRequired ? "Enabled" : "Disabled"}</div>
              <div>
                Sandbox PostgreSQL:{" "}
                {databaseEnabled
                  ? `Enabled (${dbState?.db_name || "provisioning"} as ${dbState?.db_user || "isolated role"})`
                  : "Disabled"}
              </div>
              <div className="pt-2 text-[11px] text-slate-400 leading-relaxed">
                Security Enforcement: non-root uid=1000 · external internet disabled ·{" "}
                {databaseEnabled
                  ? "internal Docker DB bridge + dedicated per-student DB/role"
                  : "network=none"}{" "}
                · read-only rootfs · cap_drop=ALL · ephemeral execution container destroyed after run
              </div>
            </div>
          )}
        </div>
      )}

      {/* Interactive Stdin Bar */}
      {stdinRequired && tab !== "database" && (
        <form
          onSubmit={handleStdinSubmit}
          className="flex items-center gap-2 border-t border-slate-200 bg-slate-50 p-2.5"
        >
          <Input
            placeholder={
              isRunning
                ? "Type stdin input (e.g. for Java Scanner) and press Enter..."
                : "Stdin ready — click Run to send interactive input"
            }
            value={stdinText}
            onChange={(e) => setStdinText(e.target.value)}
            disabled={!isRunning}
            className="h-8 text-xs font-mono"
          />
          <Button type="submit" size="sm" className="h-8 gap-1" disabled={!isRunning}>
            <Send className="h-3.5 w-3.5" />
            Send
          </Button>
        </form>
      )}
    </div>
  );
}
