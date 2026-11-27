"use client";

import { useEffect, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Save } from "lucide-react";
import {
  createFile,
  deleteFile,
  getWorkspace,
  getWorkspaceFiles,
  updateFile,
} from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { Diagnostic, ExecutionSocketClient } from "@/lib/websocket";
import { FileTree } from "@/components/workspace/FileTree";
import { MonacoEditor } from "@/components/workspace/MonacoEditor";
import { ExecutionPanel } from "@/components/workspace/ExecutionPanel";
import { Button } from "@/components/ui/button";

export default function WorkspacePage() {
  const params = useParams<{ workspaceId: string }>();
  const workspaceId = params.workspaceId;
  const router = useRouter();
  const queryClient = useQueryClient();
  const { token, loading } = useAuthStore();

  const [activeFile, setActiveFile] = useState<string | null>(null);
  const [editorContent, setEditorContent] = useState("");
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [jumpToLine, setJumpToLine] = useState<{ line: number; column: number } | null>(null);

  // Execution state
  const [isRunning, setIsRunning] = useState(false);
  const [execStatus, setExecStatus] = useState("idle");
  const [stdout, setStdout] = useState("");
  const [stderr, setStderr] = useState("");
  const [diagnostics, setDiagnostics] = useState<Diagnostic[]>([]);
  const [exitCode, setExitCode] = useState<number | null>(null);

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

  useEffect(() => {
    if (files.length > 0 && !activeFile) {
      const preferred =
        files.find((f) => f.name === workspace?.start_file) || files[0];
      setActiveFile(preferred.name);
      setEditorContent(preferred.content);
      setDirty(false);
    }
  }, [files, activeFile, workspace]);

  useEffect(() => {
    if (!token || !workspaceId) return;
    const client = new ExecutionSocketClient(workspaceId, token, {
      onStarted: () => {
        setIsRunning(true);
        setExecStatus("running");
        setStdout("");
        setStderr("");
        setDiagnostics([]);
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

  const handleSelectFile = (filename: string) => {
    const found = files.find((f) => f.name === filename);
    if (found) {
      setActiveFile(found.name);
      setEditorContent(found.content);
      setDirty(false);
    }
  };

  const handleSave = async () => {
    if (!activeFile) return;
    setSaving(true);
    try {
      await updateFile(workspaceId, activeFile, editorContent);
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
    setEditorContent("");
    setDirty(false);
  };

  const handleDeleteFile = async (filename: string) => {
    await deleteFile(workspaceId, filename);
    await queryClient.invalidateQueries({ queryKey: ["workspace-files", workspaceId] });
    if (activeFile === filename) {
      setActiveFile(null);
      setEditorContent("");
    }
  };

  const handleRun = async () => {
    if (dirty && activeFile) {
      await handleSave();
    }
    const startFile = workspace?.start_file || activeFile || "Main.java";
    wsClientRef.current?.startExecution(startFile);
  };

  return (
    <div className="flex h-screen flex-col bg-slate-50">
      {/* Top Bar */}
      <header className="flex h-12 shrink-0 items-center justify-between border-b border-slate-200 bg-white px-4">
        <div className="flex items-center gap-3">
          <Link href="/dashboard">
            <Button variant="outline" size="sm">
              Dashboard
            </Button>
          </Link>
          <span className="text-sm font-semibold text-slate-900">
            {workspace ? `${workspace.template_id} · ${workspace.start_file}` : "Workspace"}
          </span>
          {activeFile && (
            <span className="text-xs text-slate-500">
              {activeFile} {dirty ? "(unsaved)" : ""}
            </span>
          )}
        </div>
        <Button size="sm" variant="outline" onClick={handleSave} disabled={!dirty || saving} className="gap-1.5">
          <Save className="h-3.5 w-3.5" />
          {saving ? "Saving..." : "Save (Ctrl+S)"}
        </Button>
      </header>

      {/* 3-pane IDE */}
      <div className="grid flex-1 grid-cols-12 overflow-hidden">
        <div className="col-span-2 overflow-hidden">
          <FileTree
            files={files}
            activeFile={activeFile}
            onSelect={handleSelectFile}
            onCreate={handleCreateFile}
            onDelete={handleDeleteFile}
          />
        </div>

        <div className="col-span-6 overflow-hidden">
          {activeFile ? (
            <MonacoEditor
              filename={activeFile}
              value={editorContent}
              onChange={(val) => {
                setEditorContent(val);
                setDirty(true);
              }}
              onSave={handleSave}
              jumpToLine={jumpToLine}
            />
          ) : (
            <div className="flex h-full items-center justify-center text-sm text-slate-400">
              Select or create a file to begin coding.
            </div>
          )}
        </div>

        <div className="col-span-4 overflow-hidden">
          <ExecutionPanel
            isRunning={isRunning}
            status={execStatus}
            stdout={stdout}
            stderr={stderr}
            diagnostics={diagnostics}
            exitCode={exitCode}
            stdinRequired={workspace?.stdin_required ?? true}
            onRun={handleRun}
            onCancel={() => wsClientRef.current?.cancelExecution()}
            onSendStdin={(data) => wsClientRef.current?.sendStdin(data)}
            onSelectDiagnostic={(d) =>
              setJumpToLine({ line: d.line, column: d.column })
            }
          />
        </div>
      </div>
    </div>
  );
}
