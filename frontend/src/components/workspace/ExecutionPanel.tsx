"use client";

import { useEffect, useRef, useState } from "react";
import {
  Activity,
  AlertCircle,
  Play,
  Send,
  Sparkles,
  Square,
  Terminal,
  Wifi,
  WifiOff,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Diagnostic } from "@/lib/websocket";

interface ExecutionPanelProps {
  wsConnected: boolean;
  isRunning: boolean;
  status: string;
  stdout: string;
  stderr: string;
  diagnostics: Diagnostic[];
  exitCode: number | null;
  stdinRequired: boolean;
  aiExplanation: string | null;
  explaining: boolean;
  onRun: () => void;
  onCancel: () => void;
  onSendStdin: (data: string) => void;
  onSelectDiagnostic: (d: Diagnostic) => void;
  onExplainDiagnostics: () => void;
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
  aiExplanation,
  explaining,
  onRun,
  onCancel,
  onSendStdin,
  onSelectDiagnostic,
  onExplainDiagnostics,
}: ExecutionPanelProps) {
  const [manualTab, setManualTab] = useState<"stdout" | "stderr" | "diagnostics" | "status" | null>(null);
  const [stdinText, setStdinText] = useState("");
  const outputEndRef = useRef<HTMLDivElement | null>(null);

  const tab =
    manualTab ?? (diagnostics.length > 0 && status === "failed" ? "diagnostics" : "stdout");
  const setTab = (next: "stdout" | "stderr" | "diagnostics" | "status") => setManualTab(next);

  useEffect(() => {
    outputEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [stdout, stderr]);

  const handleStdinSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    onSendStdin(stdinText + "\n");
    setStdinText("");
  };

  return (
    <div className="flex h-full flex-col border-l border-slate-200 bg-white">
      <div className="flex items-center justify-between border-b border-slate-200 px-3 py-2">
        <div className="flex items-center gap-2">
          <span
            className="flex items-center gap-1 text-[11px] font-medium text-slate-500"
            title={wsConnected ? "WebSocket Gateway Connected" : "Disconnected"}
          >
            {wsConnected ? (
              <Wifi className="h-3.5 w-3.5 text-emerald-600" />
            ) : (
              <WifiOff className="h-3.5 w-3.5 text-red-500" />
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

        <div className="flex items-center gap-2">
          {!isRunning ? (
            <Button
              variant="success"
              size="sm"
              onClick={() => {
                setManualTab(null);
                onRun();
              }}
              disabled={!wsConnected}
              className="gap-1.5"
            >
              <Play className="h-3.5 w-3.5" />
              Run Code
            </Button>
          ) : (
            <Button variant="destructive" size="sm" onClick={onCancel} className="gap-1.5">
              <Square className="h-3.5 w-3.5" />
              Stop
            </Button>
          )}
        </div>
      </div>

      {/* Tabs */}
      <div className="flex border-b border-slate-200 bg-slate-50 text-xs">
        <button
          type="button"
          onClick={() => setTab("stdout")}
          className={`flex items-center gap-1.5 px-3 py-2 font-medium ${
            tab === "stdout"
              ? "border-b-2 border-slate-900 bg-white text-slate-900"
              : "text-slate-500 hover:text-slate-800"
          }`}
        >
          <Terminal className="h-3.5 w-3.5" />
          Output
        </button>
        <button
          type="button"
          onClick={() => setTab("stderr")}
          className={`flex items-center gap-1.5 px-3 py-2 font-medium ${
            tab === "stderr"
              ? "border-b-2 border-slate-900 bg-white text-slate-900"
              : "text-slate-500 hover:text-slate-800"
          }`}
        >
          Errors
          {stderr && <span className="h-1.5 w-1.5 rounded-full bg-red-500" />}
        </button>
        <button
          type="button"
          onClick={() => setTab("diagnostics")}
          className={`flex items-center gap-1.5 px-3 py-2 font-medium ${
            tab === "diagnostics"
              ? "border-b-2 border-slate-900 bg-white text-slate-900"
              : "text-slate-500 hover:text-slate-800"
          }`}
        >
          <AlertCircle className="h-3.5 w-3.5" />
          Diagnostics ({diagnostics.length})
        </button>
        <button
          type="button"
          onClick={() => setTab("status")}
          className={`flex items-center gap-1.5 px-3 py-2 font-medium ${
            tab === "status"
              ? "border-b-2 border-slate-900 bg-white text-slate-900"
              : "text-slate-500 hover:text-slate-800"
          }`}
        >
          <Activity className="h-3.5 w-3.5" />
          Status
        </button>
      </div>

      {/* Tab Content */}
      <div className="flex-1 overflow-auto bg-slate-950 p-3 font-mono text-xs text-slate-100">
        {tab === "stdout" && (
          <div>
            <pre className="whitespace-pre-wrap break-words leading-relaxed">
              {stdout || (isRunning ? "Running inside isolated container...\n" : "Click Run Code to execute inside an isolated Docker sandbox.")}
            </pre>
            {stderr && (
              <pre className="mt-2 whitespace-pre-wrap break-words text-red-400">{stderr}</pre>
            )}
            <div ref={outputEndRef} />
          </div>
        )}

        {tab === "stderr" && (
          <pre className="whitespace-pre-wrap break-words text-red-400">
            {stderr || "No stderr output."}
          </pre>
        )}

        {tab === "diagnostics" && (
          <div className="space-y-2.5">
            {diagnostics.length === 0 ? (
              <p className="text-slate-400">No compiler diagnostics reported.</p>
            ) : (
              <>
                <div className="flex items-center justify-between">
                  <span className="text-[11px] text-slate-400">
                    Authoritative compiler output (click to jump to line):
                  </span>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={onExplainDiagnostics}
                    disabled={explaining}
                    className="h-7 gap-1 text-[11px] bg-slate-900 text-slate-100 border-slate-700 hover:bg-slate-800"
                  >
                    <Sparkles className="h-3 w-3" />
                    {explaining ? "Explaining..." : "Explain Error"}
                  </Button>
                </div>

                {diagnostics.map((d, idx) => (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => onSelectDiagnostic(d)}
                    className="w-full rounded border border-red-800/60 bg-red-950/40 p-2.5 text-left hover:bg-red-950/70"
                  >
                    <div className="font-semibold text-red-300">
                      {d.file}
                      {d.line ? `:${d.line}` : ""}
                      {d.column ? `:${d.column}` : ""} ({d.severity})
                    </div>
                    <div className="mt-0.5 text-slate-200">{d.message}</div>
                  </button>
                ))}

                {aiExplanation && (
                  <div className="rounded border border-sky-800/60 bg-sky-950/40 p-3 text-slate-200">
                    <div className="mb-1 text-[11px] font-semibold text-sky-300">
                      Optional AI Explanation (non-authoritative)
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
            <div className="pt-2 text-[11px] text-slate-400">
              Isolation: non-root (uid=1000) · network=none · read-only rootfs · ephemeral container destroyed after run
            </div>
          </div>
        )}
      </div>

      {/* Interactive Stdin Bar */}
      {stdinRequired && (
        <form
          onSubmit={handleStdinSubmit}
          className="flex items-center gap-2 border-t border-slate-200 bg-slate-50 p-2.5"
        >
          <Input
            placeholder={
              isRunning
                ? "Type stdin input (e.g. for Java Scanner) and press Enter..."
                : "Stdin ready — start Run Code to send input"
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
