"use client";

import { useState } from "react";
import { Play, Square, Terminal, AlertCircle, Activity, Send } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Diagnostic } from "@/lib/websocket";

interface ExecutionPanelProps {
  isRunning: boolean;
  status: string;
  stdout: string;
  stderr: string;
  diagnostics: Diagnostic[];
  exitCode: number | null;
  stdinRequired: boolean;
  onRun: () => void;
  onCancel: () => void;
  onSendStdin: (data: string) => void;
  onSelectDiagnostic: (d: Diagnostic) => void;
}

export function ExecutionPanel({
  isRunning,
  status,
  stdout,
  stderr,
  diagnostics,
  exitCode,
  stdinRequired,
  onRun,
  onCancel,
  onSendStdin,
  onSelectDiagnostic,
}: ExecutionPanelProps) {
  const [tab, setTab] = useState<"stdout" | "stderr" | "diagnostics" | "status">("stdout");
  const [stdinText, setStdinText] = useState("");

  const handleStdinSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!stdinText) return;
    onSendStdin(stdinText + "\n");
    setStdinText("");
  };

  return (
    <div className="flex h-full flex-col border-l border-slate-200 bg-white">
      <div className="flex items-center justify-between border-b border-slate-200 px-3 py-2">
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Execution
          </span>
          <Badge
            variant={
              isRunning
                ? "warning"
                : exitCode === 0
                ? "success"
                : exitCode !== null
                ? "destructive"
                : "outline"
            }
          >
            {status || "idle"}
          </Badge>
        </div>

        <div className="flex items-center gap-2">
          {!isRunning ? (
            <Button variant="success" size="sm" onClick={onRun} className="gap-1.5">
              <Play className="h-3.5 w-3.5" />
              Run
            </Button>
          ) : (
            <Button variant="destructive" size="sm" onClick={onCancel} className="gap-1.5">
              <Square className="h-3.5 w-3.5" />
              Cancel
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

      {/* Tab Body */}
      <div className="flex-1 overflow-auto bg-slate-950 p-3 font-mono text-xs text-slate-100">
        {tab === "stdout" && (
          <pre className="whitespace-pre-wrap break-words">
            {stdout || "Click Run to execute your code."}
          </pre>
        )}

        {tab === "stderr" && (
          <pre className="whitespace-pre-wrap break-words text-red-400">
            {stderr || "No runtime errors."}
          </pre>
        )}

        {tab === "diagnostics" && (
          <div className="space-y-2">
            {diagnostics.length === 0 ? (
              <p className="text-slate-400">No compiler diagnostics.</p>
            ) : (
              diagnostics.map((d, idx) => (
                <button
                  key={idx}
                  type="button"
                  onClick={() => onSelectDiagnostic(d)}
                  className="w-full rounded border border-red-800/60 bg-red-950/40 p-2 text-left hover:bg-red-950/70"
                >
                  <div className="font-semibold text-red-300">
                    {d.file}:{d.line}:{d.column} ({d.severity})
                  </div>
                  <div className="text-slate-200 mt-0.5">{d.message}</div>
                </button>
              ))
            )}
          </div>
        )}

        {tab === "status" && (
          <div className="space-y-1.5 text-slate-300">
            <div>Status: {status || "idle"}</div>
            <div>Exit Code: {exitCode !== null ? exitCode : "N/A"}</div>
            <div>Interactive Stdin: {stdinRequired ? "Enabled" : "Disabled"}</div>
          </div>
        )}
      </div>

      {/* Stdin input box */}
      {isRunning && stdinRequired && (
        <form
          onSubmit={handleStdinSubmit}
          className="flex items-center gap-2 border-t border-slate-200 bg-slate-50 p-2"
        >
          <Input
            placeholder="Enter stdin line and press Enter..."
            value={stdinText}
            onChange={(e) => setStdinText(e.target.value)}
            className="h-8 text-xs font-mono"
          />
          <Button type="submit" size="sm" className="h-8 gap-1">
            <Send className="h-3.5 w-3.5" />
            Send
          </Button>
        </form>
      )}
    </div>
  );
}
