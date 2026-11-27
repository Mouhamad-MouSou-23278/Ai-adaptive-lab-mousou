"use client";

import { useEffect, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Moon, Save, ShieldCheck, Sun } from "lucide-react";
import {
  createFile,
  deleteFile,
  explainCompilerError,
  getWorkspace,
  getWorkspaceFiles,
  renameFile,
  updateFile,
} from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { Diagnostic, ExecutionSocketClient } from "@/lib/websocket";
import { FileTree } from "@/components/workspace/FileTree";
import { MonacoEditor } from "@/components/workspace/MonacoEditor";
import { ExecutionPanel } from "@/components/workspace/ExecutionPanel";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

export default function WorkspacePage() {
  const params = useParams<{ workspaceId: string }>();
  const workspaceId = params.workspaceId;
  const router = useRouter();
  const queryClient = useQueryClient();
  const { token, loading } = useAuthStore();

  const [activeFile, setActiveFile] = useState<string | null>(null);
  const [openTabs, setOpenTabs] = useState<string[]>([]);
  const [editorContent, setEditorContent] = useState("");
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editorTheme, setEditorTheme] = useState<"vs-dark" | "light">("vs-dark");
  const [jumpToLine, setJumpToLine] = useState<{ line: number; column: number } | null>(null);

  // Execution state
  const [wsConnected, setWsConnected] = useState(false);
  const [isRunning, setIsRunning] = useState(false);
  const [execStatus, setExecStatus] = useState("idle");
  const [stdout, setStdout] = useState("");
  const [stderr, setStderr] = useState("");
  const [diagnostics, setDiagnostics] = useState<Diagnostic[]>([]);
  const [exitCode, setExitCode] = useState<number | null>(null);
  const [aiExplanation, setAiExplanation] = useState<string | null>(null);
  const [explaining, setExplaining] = useState(false);

  const wsClientRef = useRef<ExecutionSocketClient | null>(null);

  useEffect(() => {
    if (!loading && !token) {
      router.replace("/login");
    }
  }, [loading, token, router]);

  const { data: workspace } = useQuery({
    queryKey: ["workspace", workspaceId],
    queryFn: () => getWorkspace(workspaceId),
    enabled: !!token && !!workspaceId,
  });

  const { data: files = [] } = useQuery({
    queryKey: ["workspace-files", workspaceId],
    queryFn: () => getWorkspaceFiles(workspaceId),
    enabled: !!token && !!workspaceId,
  });

  const preferredFile = files.find((f) => f.name === workspace?.start_file) || files[0];
  const resolvedActiveFile = activeFile ?? preferredFile?.name ?? null;
  const resolvedOpenTabs =
    openTabs.length > 0 ? openTabs : resolvedActiveFile ? [resolvedActiveFile] : [];
  const resolvedContent = dirty
    ? editorContent
    : files.find((f) => f.name === resolvedActiveFile)?.content ?? "";

  useEffect(() => {
    if (!token || !workspaceId) return;
    const client = new ExecutionSocketClient(workspaceId, token, {
      onConnect: () => setWsConnected(true),
      onClose: () => setWsConnected(false),
      onStarted: () => {
        setIsRunning(true);
        setExecStatus("starting");
        setStdout("");
        setStderr("");
        setDiagnostics([]);
        setAiExplanation(null);
        setExitCode(null);
      },
      onStdout: (chunk) => setStdout((prev) => prev + chunk),
      onStderr: (chunk) => setStderr((prev) => prev + chunk),
      onDiagnostics: (diags) => setDiagnostics(diags),
      onStatus: (st) => setExecStatus(st),
      onExitCode: (code) => setExitCode(code),
      onTimeout: (msg) => {
        setStderr((prev) => prev + `\n[TIMEOUT] ${msg}\n`);
        setExecStatus("timeout");
      },
      onError: (msg) => {
        setStderr((prev) => prev + `\n[ERROR] ${msg}\n`);
      },
      onFinished: () => {
        setIsRunning(false);
      },
    });
    client.connect();
    wsClientRef.current = client;
    return () => {
      client.disconnect();
      wsClientRef.current = null;
    };
  }, [token, workspaceId]);

  const handleSelectFile = async (filename: string) => {
    if (dirty && resolvedActiveFile) {
      await handleSave();
    }
    const found = files.find((f) => f.name === filename);
    if (found) {
      setActiveFile(found.name);
      setOpenTabs((prev) => {
        const base = prev.length > 0 ? prev : resolvedOpenTabs;
        return base.includes(found.name) ? base : [...base, found.name];
      });
      setEditorContent(found.content);
      setDirty(false);
    }
  };

  const handleSave = async () => {
    if (!resolvedActiveFile) return;
    setSaving(true);
    try {
      await updateFile(workspaceId, resolvedActiveFile, resolvedContent);
      setDirty(false);
      await queryClient.invalidateQueries({ queryKey: ["workspace-files", workspaceId] });
    } finally {
      setSaving(false);
    }
  };

  const handleCreateFile = async (filename: string) => {
    await createFile(workspaceId, filename, "");
    await queryClient.invalidateQueries({ queryKey: ["workspace-files", workspaceId] });
    setActiveFile(filename);
    setOpenTabs((prev) => {
      const base = prev.length > 0 ? prev : resolvedOpenTabs;
      return base.includes(filename) ? base : [...base, filename];
    });
    setEditorContent("");
    setDirty(false);
  };

  const handleRenameFile = async (oldName: string, newName: string) => {
    const updated = await renameFile(workspaceId, oldName, newName);
    await queryClient.invalidateQueries({ queryKey: ["workspace-files", workspaceId] });
    setOpenTabs((prev) => prev.map((t) => (t === oldName ? newName : t)));
    if (resolvedActiveFile === oldName) {
      setActiveFile(updated.name);
      setEditorContent(updated.content);
      setDirty(false);
    }
  };

  const handleDeleteFile = async (filename: string) => {
    await deleteFile(workspaceId, filename);
    await queryClient.invalidateQueries({ queryKey: ["workspace-files", workspaceId] });
    setOpenTabs((prev) => prev.filter((t) => t !== filename));
    if (resolvedActiveFile === filename) {
      setActiveFile(null);
      setEditorContent("");
      setDirty(false);
    }
  };

  const handleRun = async () => {
    if (dirty && resolvedActiveFile) {
      await handleSave();
    }
    const startFile = workspace?.start_file || resolvedActiveFile || "Main.java";
    wsClientRef.current?.startExecution(startFile);
  };

  const handleExplainDiagnostics = async () => {
    if (diagnostics.length === 0) return;
    setExplaining(true);
    try {
      const targetFile =
        diagnostics[0]?.file || resolvedActiveFile || workspace?.start_file || "Main.java";
      const explanation = await explainCompilerError(workspaceId, targetFile, diagnostics);
      setAiExplanation(explanation);
    } finally {
      setExplaining(false);
    }
  };

  const totalBytes = files.reduce((sum, f) => sum + f.size_bytes, 0);

  return (
    <div className="flex h-screen flex-col bg-[#F6F8FA]">
      {/* Top Bar */}
      <header className="flex h-12 shrink-0 items-center justify-between border-b border-slate-200 bg-white px-4">
        <div className="flex items-center gap-3">
          <Link href="/dashboard">
            <Button variant="outline" size="sm" className="gap-1.5">
              <ArrowLeft className="h-3.5 w-3.5" />
              Portal
            </Button>
          </Link>
          <div className="flex items-center gap-2">
            <span className="text-sm font-semibold text-slate-900">
              {workspace
                ? `${workspace.course_code}: ${workspace.course_name}`
                : "Virtual Lab IDE"}
            </span>
            {workspace && <Badge variant="outline">{workspace.template_id}</Badge>}
            <span className="hidden items-center gap-1 text-[11px] text-emerald-700 md:inline-flex">
              <ShieldCheck className="h-3.5 w-3.5" />
              Isolated Sandbox
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Button
            size="sm"
            variant="ghost"
            onClick={() => setEditorTheme((t) => (t === "vs-dark" ? "light" : "vs-dark"))}
            title="Toggle Editor Theme"
          >
            {editorTheme === "vs-dark" ? (
              <Sun className="h-4 w-4" />
            ) : (
              <Moon className="h-4 w-4" />
            )}
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={handleSave}
            disabled={!dirty || saving}
            className="gap-1.5"
          >
            <Save className="h-3.5 w-3.5" />
            {saving ? "Saving..." : dirty ? "Save *" : "Saved"}
          </Button>
        </div>
      </header>

      {/* 3-pane IDE */}
      <div className="grid flex-1 grid-cols-12 overflow-hidden">
        <div className="col-span-2 overflow-hidden">
          <FileTree
            files={files}
            activeFile={resolvedActiveFile}
            startFile={workspace?.start_file || "Main.java"}
            maxFiles={workspace?.max_files || 30}
            totalBytes={totalBytes}
            onSelect={handleSelectFile}
            onCreate={handleCreateFile}
            onRename={handleRenameFile}
            onDelete={handleDeleteFile}
          />
        </div>

        <div className="col-span-6 flex flex-col overflow-hidden bg-slate-900">
          {resolvedOpenTabs.length > 0 && (
            <div className="flex items-center overflow-x-auto border-b border-slate-800 bg-slate-950 text-xs">
              {resolvedOpenTabs.map((tabName) => (
                <button
                  key={tabName}
                  type="button"
                  onClick={() => handleSelectFile(tabName)}
                  className={`px-3 py-2 border-r border-slate-800 font-mono ${
                    tabName === resolvedActiveFile
                      ? "bg-slate-900 text-white border-t-2 border-t-sky-400"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {tabName}
                  {tabName === resolvedActiveFile && dirty ? " •" : ""}
                </button>
              ))}
            </div>
          )}

          <div className="flex-1 overflow-hidden">
            {resolvedActiveFile ? (
              <MonacoEditor
                filename={resolvedActiveFile}
                value={resolvedContent}
                onChange={(val) => {
                  setEditorContent(val);
                  setDirty(true);
                }}
                onSave={handleSave}
                jumpToLine={jumpToLine}
                theme={editorTheme}
              />
            ) : (
              <div className="flex h-full items-center justify-center text-sm text-slate-400">
                Select or create a file to begin coding.
              </div>
            )}
          </div>
        </div>

        <div className="col-span-4 overflow-hidden">
          <ExecutionPanel
            wsConnected={wsConnected}
            isRunning={isRunning}
            status={execStatus}
            stdout={stdout}
            stderr={stderr}
            diagnostics={diagnostics}
            exitCode={exitCode}
            stdinRequired={workspace?.stdin_required ?? true}
            aiExplanation={aiExplanation}
            explaining={explaining}
            onRun={handleRun}
            onCancel={() => wsClientRef.current?.cancelExecution()}
            onSendStdin={(data) => wsClientRef.current?.sendStdin(data)}
            onSelectDiagnostic={async (d) => {
              if (d.file && d.file !== resolvedActiveFile) {
                await handleSelectFile(d.file);
              }
              if (d.line) {
                setJumpToLine({ line: d.line, column: d.column || 1 });
              }
            }}
            onExplainDiagnostics={handleExplainDiagnostics}
          />
        </div>
      </div>
    </div>
  );
}
