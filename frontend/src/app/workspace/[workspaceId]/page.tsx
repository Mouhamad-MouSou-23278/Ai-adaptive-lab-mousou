"use client";

import { useEffect, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  Bot,
  Database,
  Languages,
  Lightbulb,
  Moon,
  Save,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Sun,
  Wrench,
  X,
} from "lucide-react";
import {
  aiAutoFix,
  aiExplainSelection,
  aiOptimizeSelection,
  createFile,
  DBState,
  deleteFile,
  explainCompilerError,
  getWorkspace,
  getWorkspaceDbState,
  getWorkspaceFiles,
  ProposedEdit,
  renameFile,
  resetWorkspaceDb,
  SQLStatementResult,
  traceCodeExecution,
  updateFile,
  VisualizerTraceResult,
} from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { useThemeStore } from "@/lib/theme";
import { Diagnostic, ExecutionSocketClient } from "@/lib/websocket";
import { FileTree } from "@/components/workspace/FileTree";
import { EditorSelectionInfo, MonacoEditor } from "@/components/workspace/MonacoEditor";
import { ExecutionPanel } from "@/components/workspace/ExecutionPanel";
import { ChatItem } from "@/components/workspace/WorkspaceAIChat";
import { FloatingAssistantWindow } from "@/components/workspace/FloatingAssistantWindow";
import { ThemeSwitcher } from "@/components/ui/ThemeSwitcher";
import { DiffReviewModal, DiffReviewPayload } from "@/components/workspace/DiffReviewModal";
import CodeAnimationStudio from "@/components/workspace/CodeAnimationStudio";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

export default function WorkspacePage() {
  const params = useParams<{ workspaceId: string }>();
  const workspaceId = params.workspaceId;
  const router = useRouter();
  const queryClient = useQueryClient();
  const { token, loading } = useAuthStore();
  const { uiLang, setUiLang } = useThemeStore();

  const [activeFile, setActiveFile] = useState<string | null>(null);
  const [openTabs, setOpenTabs] = useState<string[]>([]);
  const [editorContent, setEditorContent] = useState("");
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editorTheme, setEditorTheme] = useState<"vs-dark" | "light">("vs-dark");
  const [jumpToLine, setJumpToLine] = useState<{ line: number; column: number } | null>(null);
  const [selection, setSelection] = useState<EditorSelectionInfo | null>(null);

  // Execution & DB state
  const [wsConnected, setWsConnected] = useState(false);
  const [isRunning, setIsRunning] = useState(false);
  const [execStatus, setExecStatus] = useState("idle");
  const [stdout, setStdout] = useState("");
  const [stderr, setStderr] = useState("");
  const [diagnostics, setDiagnostics] = useState<Diagnostic[]>([]);
  const [exitCode, setExitCode] = useState<number | null>(null);
  const [dbState, setDbState] = useState<DBState | null>(null);
  const [sqlResults, setSqlResults] = useState<SQLStatementResult[]>([]);
  const [sqlError, setSqlError] = useState<string | null>(null);
  const [lastSqlDurationMs, setLastSqlDurationMs] = useState<number | null>(null);
  const [lastSqlFilename, setLastSqlFilename] = useState<string | null>(null);
  const [forcedPanelTab, setForcedPanelTab] = useState<
    "stdout" | "stderr" | "diagnostics" | "database" | "visualizer" | "status" | null
  >(null);
  const [visualTrace, setVisualTrace] = useState<VisualizerTraceResult | null>(null);
  const [tracingVisual, setTracingVisual] = useState(false);
  const [showAnimationStudio, setShowAnimationStudio] = useState(false);

  // AI IDE state
  const [showAiDrawer, setShowAiDrawer] = useState(true);
  const [chatMessages, setChatMessages] = useState<ChatItem[]>([]);
  const [aiExplanation, setAiExplanation] = useState<string | null>(null);
  const [selectionExplainCard, setSelectionExplainCard] = useState<{
    filename: string;
    text: string;
    provider: string;
  } | null>(null);
  const [explaining, setExplaining] = useState(false);
  const [explainingSelection, setExplainingSelection] = useState(false);
  const [optimizing, setOptimizing] = useState(false);
  const [autoFixing, setAutoFixing] = useState(false);
  const [pendingDiff, setPendingDiff] = useState<{
    payload: DiffReviewPayload;
    chatMsgId?: string;
  } | null>(null);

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

  const { data: initialDbState } = useQuery({
    queryKey: ["workspace-db-state", workspaceId],
    queryFn: () => getWorkspaceDbState(workspaceId),
    enabled: !!token && !!workspaceId && !!workspace?.database_enabled,
  });

  const resolvedDbState = dbState ?? initialDbState ?? null;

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
      onSqlResult: (ev) => {
        setSqlResults(ev.results);
        setSqlError(ev.error);
        setLastSqlDurationMs(ev.total_duration_ms);
        setLastSqlFilename(ev.filename);
        setForcedPanelTab("database");
      },
      onDbState: (state) => {
        setDbState(state);
      },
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
      setSelection(null);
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

  const runTargetFile = async (targetFile: string) => {
    if (dirty && resolvedActiveFile) {
      await handleSave();
    }
    wsClientRef.current?.startExecution(targetFile);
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

  const handleExplainSelection = async () => {
    if (!resolvedActiveFile) return;
    if (dirty) await handleSave();
    setExplainingSelection(true);
    try {
      const res = await aiExplainSelection(
        workspaceId,
        resolvedActiveFile,
        selection?.text || resolvedContent,
        undefined,
        uiLang
      );
      setSelectionExplainCard({
        filename: resolvedActiveFile,
        text: res.explanation,
        provider: res.provider_used,
      });
    } finally {
      setExplainingSelection(false);
    }
  };

  const handleTraceVisual = async () => {
    if (!resolvedActiveFile) return;
    if (dirty) await handleSave();
    setTracingVisual(true);
    setForcedPanelTab("visualizer");
    try {
      const isSql = resolvedActiveFile.toLowerCase().endsWith(".sql");
      // Build all workspace files for multi-file context
      const allFiles: Record<string, string> = {};
      files.forEach((f) => { allFiles[f.name] = f.content; });
      const trace = await traceCodeExecution({
        language: isSql ? "sql" : workspace?.language || "java",
        code: isSql ? "" : resolvedContent,
        sql_query: isSql ? resolvedContent : undefined,
        workspace_id: workspaceId,
        target_language: uiLang,
        files: allFiles,
      });
      setVisualTrace(trace);
      // Open full-screen animation studio
      setShowAnimationStudio(true);
    } finally {
      setTracingVisual(false);
    }
  };

  const handleOptimizeSelection = async () => {
    if (!resolvedActiveFile) return;
    if (dirty) await handleSave();
    setOptimizing(true);
    try {
      const res = await aiOptimizeSelection(
        workspaceId,
        resolvedActiveFile,
        selection?.text || ""
      );
      setPendingDiff({
        payload: {
          title: "Security, Efficiency & Clean-Code Optimization",
          targetFile: res.target_file,
          explanation: res.summary,
          improvements: res.improvements,
          originalCode: res.original_code,
          proposedCode: res.proposed_code,
          providerUsed: res.provider_used,
        },
      });
    } finally {
      setOptimizing(false);
    }
  };

  const handleAutoFix = async () => {
    if (!resolvedActiveFile) return;
    if (dirty) await handleSave();
    setAutoFixing(true);
    try {
      const res = await aiAutoFix(workspaceId, {
        active_file: resolvedActiveFile,
        diagnostics,
        terminal_stdout: stdout,
        terminal_stderr: stderr,
        sql_error: sqlError,
      });
      setPendingDiff({
        payload: {
          title: `Auto-Fix Mode: ${res.root_cause}`,
          targetFile: res.target_file,
          explanation: res.explanation || res.root_cause,
          securityNotes: res.security_notes,
          originalCode: res.original_code,
          proposedCode: res.proposed_code,
          providerUsed: res.provider_used,
        },
      });
    } finally {
      setAutoFixing(false);
    }
  };

  const handleReviewProposedEdit = (chatMsgId: string, edit: ProposedEdit) => {
    setPendingDiff({
      chatMsgId,
      payload: {
        title: edit.action_label,
        targetFile: edit.target_file,
        explanation: edit.explanation || "Review proposed file update before saving.",
        originalCode: edit.original_code,
        proposedCode: edit.proposed_code,
      },
    });
  };

  const handleAcceptDiff = async (targetFile: string, newCode: string) => {
    await updateFile(workspaceId, targetFile, newCode);
    await queryClient.invalidateQueries({ queryKey: ["workspace-files", workspaceId] });
    if (resolvedActiveFile === targetFile) {
      setEditorContent(newCode);
      setDirty(false);
    }
    if (pendingDiff?.chatMsgId) {
      setChatMessages((prev) =>
        prev.map((m) =>
          m.id === pendingDiff.chatMsgId ? { ...m, editDecision: "accepted" } : m
        )
      );
    }
    setPendingDiff(null);
  };

  const handleRejectDiff = () => {
    if (pendingDiff?.chatMsgId) {
      setChatMessages((prev) =>
        prev.map((m) =>
          m.id === pendingDiff.chatMsgId ? { ...m, editDecision: "rejected" } : m
        )
      );
    }
    setPendingDiff(null);
  };

  const handleResetDb = async () => {
    const res = await resetWorkspaceDb(workspaceId);
    setDbState(res.state);
    setSqlResults([]);
    setSqlError(res.init_error);
  };

  const totalBytes = files.reduce((sum, f) => sum + f.size_bytes, 0);

  return (
    <div className="flex h-screen flex-col bg-[#f4f6fb]">
      {/* Top IDE Bar */}
      <header className="flex h-13 shrink-0 items-center justify-between border-b border-indigo-100 bg-white px-4 shadow-2xs">
        <div className="flex items-center gap-3 min-w-0">
          <Link href="/dashboard">
            <Button variant="outline" size="sm" className="gap-1.5">
              <ArrowLeft className="h-3.5 w-3.5" />
              Portal
            </Button>
          </Link>
          <div className="flex items-center gap-2 truncate">
            <span className="text-sm font-bold text-slate-900 truncate">
              {workspace
                ? `${workspace.course_code}: ${workspace.course_name}`
                : "Virtual Lab Studio"}
            </span>
            {workspace && <Badge variant="indigo">{workspace.template_id}</Badge>}
            {workspace?.database_enabled && (
              <Badge variant="teal" className="hidden sm:inline-flex gap-1">
                <Database className="h-3 w-3" />
                PostgreSQL Live
              </Badge>
            )}
            <span className="hidden items-center gap-1 text-[11px] font-medium text-emerald-700 lg:inline-flex">
              <ShieldCheck className="h-3.5 w-3.5" />
              Isolated Sandbox
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() =>
              setUiLang(uiLang === "bilingual" ? "en" : uiLang === "en" ? "ar" : "bilingual")
            }
            title="Switch AI & Visualizer Language (EN / Arabic / Bilingual)"
            className="inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[11px] font-semibold themed-surface hover:opacity-90 cursor-pointer"
          >
            <Languages className="h-3.5 w-3.5" />
            <span>{uiLang === "ar" ? "العربية" : uiLang === "bilingual" ? "EN + عربي" : "EN"}</span>
          </button>
          <ThemeSwitcher compact />
          <Button
            type="button"
            size="sm"
            variant="ai"
            onClick={handleAutoFix}
            disabled={autoFixing || !resolvedActiveFile}
            className="hidden md:inline-flex gap-1.5"
          >
            <Wrench className="h-3.5 w-3.5" />
            {autoFixing ? "Auto-Fixing..." : "Auto-Fix Error"}
          </Button>
          <Button
            type="button"
            size="sm"
            variant={showAiDrawer ? "default" : "outline"}
            onClick={() => setShowAiDrawer((v) => !v)}
            className="gap-1.5"
          >
            <Bot className="h-3.5 w-3.5" />
            AI Assistant
          </Button>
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

      {/* Main Multi-Pane Studio */}
      <div className="grid flex-1 grid-cols-12 overflow-hidden">
        {/* Left Explorer */}
        <div className="col-span-2 overflow-hidden">
          <FileTree
            files={files}
            activeFile={resolvedActiveFile}
            startFile={workspace?.start_file || "Main.java"}
            maxFiles={workspace?.max_files || 30}
            totalBytes={totalBytes}
            allowedExtensions={workspace?.allowed_extensions}
            onSelect={handleSelectFile}
            onCreate={handleCreateFile}
            onRename={handleRenameFile}
            onDelete={handleDeleteFile}
            onQuickRunSql={(fname) => {
              setForcedPanelTab("database");
              runTargetFile(fname);
            }}
          />
        </div>

        {/* Center Code & Selection AI Bar */}
        <div className="col-span-6 flex flex-col overflow-hidden bg-[#0b1120] transition-all">
          {resolvedOpenTabs.length > 0 && (
            <div className="flex items-center justify-between overflow-x-auto border-b border-slate-800 bg-slate-950 text-xs">
              <div className="flex items-center">
                {resolvedOpenTabs.map((tabName) => (
                  <button
                    key={tabName}
                    type="button"
                    onClick={() => handleSelectFile(tabName)}
                    className={`px-3 py-2 border-r border-slate-800 font-mono cursor-pointer ${
                      tabName === resolvedActiveFile
                        ? "bg-[#0b1120] text-white border-t-2 border-t-indigo-400"
                        : "text-slate-400 hover:text-slate-200"
                    }`}
                  >
                    {tabName}
                    {tabName === resolvedActiveFile && dirty ? " •" : ""}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Selection & File AI Toolbar */}
          {resolvedActiveFile && (
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 bg-slate-900/90 px-3 py-1.5 text-[11px]">
              <span className="text-slate-400">
                {selection
                  ? `Selected L${selection.startLine}–L${selection.endLine} (${selection.text.length} chars)`
                  : `Active: ${resolvedActiveFile} — select code for targeted AI actions`}
              </span>
              <div className="flex items-center gap-1.5">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={handleExplainSelection}
                  disabled={explainingSelection}
                  className="h-6 px-2 text-[11px] bg-slate-800 border-indigo-700/70 text-indigo-200 hover:bg-indigo-950 gap-1"
                >
                  <Lightbulb className="h-3 w-3 text-amber-400" />
                  {explainingSelection ? "Explaining..." : selection ? "Explain Selection" : "Explain File"}
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={handleOptimizeSelection}
                  disabled={optimizing}
                  className="h-6 px-2 text-[11px] bg-slate-800 border-emerald-700/70 text-emerald-200 hover:bg-emerald-950 gap-1"
                >
                  <ShieldAlert className="h-3 w-3 text-emerald-400" />
                  {optimizing ? "Optimizing..." : "Optimize (Security/Clean)"}
                </Button>
              </div>
            </div>
          )}

          {/* Inline Selection Explanation Card (dismissible) */}
          {selectionExplainCard && (
            <div className="border-b border-indigo-800/70 bg-indigo-950/90 px-3.5 py-2.5 text-xs text-slate-100 max-h-44 overflow-y-auto">
              <div className="flex items-center justify-between mb-1">
                <span className="flex items-center gap-1.5 font-semibold text-indigo-300">
                  <Sparkles className="h-3.5 w-3.5" />
                  Code Explanation ({selectionExplainCard.filename} · {selectionExplainCard.provider})
                </span>
                <button
                  type="button"
                  onClick={() => setSelectionExplainCard(null)}
                  className="text-slate-400 hover:text-white cursor-pointer"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
              <div className="whitespace-pre-wrap text-[11px] leading-relaxed text-slate-200">
                {selectionExplainCard.text}
              </div>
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
                onSelectionChange={setSelection}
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

        {/* Execution + PostgreSQL DB Panel */}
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
            startFile={workspace?.start_file || "Main.java"}
            activeFile={resolvedActiveFile}
            databaseEnabled={!!workspace?.database_enabled}
            dbState={resolvedDbState}
            sqlResults={sqlResults}
            sqlError={sqlError}
            lastSqlDurationMs={lastSqlDurationMs}
            lastSqlFilename={lastSqlFilename}
            aiExplanation={aiExplanation}
            explaining={explaining}
            autoFixing={autoFixing}
            visualTrace={visualTrace}
            tracingVisual={tracingVisual}
            onRunStartFile={() => runTargetFile(workspace?.start_file || resolvedActiveFile || "Main.java")}
            onRunActiveFile={() => resolvedActiveFile && runTargetFile(resolvedActiveFile)}
            onTraceVisual={handleTraceVisual}
            onJumpToLine={(line) => setJumpToLine({ line, column: 1 })}
            onCancel={() => wsClientRef.current?.cancelExecution()}
            onSendStdin={(data) => wsClientRef.current?.sendStdin(data)}
            onRunSql={(sqlText) =>
              wsClientRef.current?.runSql(sqlText, resolvedActiveFile || "console.sql")
            }
            onRefreshDb={() => wsClientRef.current?.refreshDb()}
            onResetDb={handleResetDb}
            onSelectDiagnostic={async (d) => {
              if (d.file && d.file !== resolvedActiveFile) {
                await handleSelectFile(d.file);
              }
              if (d.line) {
                setJumpToLine({ line: d.line, column: d.column || 1 });
              }
            }}
            onExplainDiagnostics={handleExplainDiagnostics}
            onAutoFix={handleAutoFix}
            forcedTab={forcedPanelTab}
            onTabChange={() => setForcedPanelTab(null)}
          />
        </div>
      </div>

      {/* Draggable / Resizable / Dockable Floating AI & Adaptive Tutor Window */}
      <FloatingAssistantWindow
        open={showAiDrawer}
        onClose={() => setShowAiDrawer(false)}
        workspaceId={workspaceId}
        files={files}
        activeFile={resolvedActiveFile}
        activeCode={resolvedContent}
        selectionText={selection?.text ?? null}
        selectionRange={
          selection
            ? { startLine: selection.startLine, endLine: selection.endLine }
            : null
        }
        terminalStdout={stdout}
        terminalStderr={stderr}
        diagnostics={diagnostics}
        sqlError={sqlError}
        autoFixing={autoFixing}
        onTriggerAutoFix={handleAutoFix}
        onReviewProposedEdit={handleReviewProposedEdit}
        onRejectInlineEdit={(chatId) =>
          setChatMessages((prev) =>
            prev.map((m) => (m.id === chatId ? { ...m, editDecision: "rejected" } : m))
          )
        }
        chatMessages={chatMessages}
        onChatMessagesChange={setChatMessages}
      />

      {/* Mandatory Human-in-the-Loop Diff Modal (Accept / Reject) */}
      <DiffReviewModal
        review={pendingDiff?.payload ?? null}
        theme={editorTheme}
        onAccept={handleAcceptDiff}
        onReject={handleRejectDiff}
      />

      {/* Full-Screen Code Animation Studio */}
      {showAnimationStudio && visualTrace && (
        <CodeAnimationStudio
          trace={visualTrace}
          sourceFiles={Object.fromEntries(files.map((f) => [f.name, f.content]))}
          activeFile={resolvedActiveFile}
          language={workspace?.language ?? "java"}
          onClose={() => setShowAnimationStudio(false)}
          initialLang={uiLang === "ar" ? "ar" : uiLang === "bilingual" ? "bilingual" : "en"}
        />
      )}
    </div>
  );
}
