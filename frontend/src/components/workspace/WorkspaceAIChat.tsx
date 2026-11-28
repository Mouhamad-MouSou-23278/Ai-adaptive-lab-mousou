"use client";

import { useState } from "react";
import {
  Bot,
  Check,
  FileCode2,
  FileText,
  Send,
  ShieldCheck,
  Sparkles,
  Terminal,
  Wrench,
  X,
} from "lucide-react";
import { aiChat, FileInfo, ProposedEdit } from "@/lib/api";
import { useThemeStore } from "@/lib/theme";
import { Diagnostic } from "@/lib/websocket";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";

export interface ChatItem {
  id: string;
  role: "user" | "assistant";
  content: string;
  proposedEdit?: ProposedEdit | null;
  editDecision?: "accepted" | "rejected" | null;
}

interface WorkspaceAIChatProps {
  workspaceId: string;
  files: FileInfo[];
  activeFile: string | null;
  selectionText: string | null;
  selectionRange: { startLine: number; endLine: number } | null;
  terminalStdout: string;
  terminalStderr: string;
  diagnostics: Diagnostic[];
  sqlError: string | null;
  autoFixing: boolean;
  onTriggerAutoFix: () => void;
  onReviewProposedEdit: (chatId: string, edit: ProposedEdit) => void;
  onRejectInlineEdit: (chatId: string) => void;
  messages: ChatItem[];
  onMessagesChange: React.Dispatch<React.SetStateAction<ChatItem[]>>;
}

export function WorkspaceAIChat({
  workspaceId,
  files,
  activeFile,
  selectionText,
  selectionRange,
  terminalStdout,
  terminalStderr,
  diagnostics,
  sqlError,
  autoFixing,
  onTriggerAutoFix,
  onReviewProposedEdit,
  onRejectInlineEdit,
  messages,
  onMessagesChange,
}: WorkspaceAIChatProps) {
  const uiLang = useThemeStore((s) => s.uiLang);
  const [selectedFiles, setSelectedFiles] = useState<string[]>(() =>
    activeFile ? [activeFile] : []
  );
  const [includeTerminal, setIncludeTerminal] = useState(true);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [contextChars, setContextChars] = useState<{ used: number; budget: number }>({
    used: 0,
    budget: 14000,
  });

  const effectiveContextFiles =
    selectedFiles.length > 0 ? selectedFiles : activeFile ? [activeFile] : [];

  const estimatedChars =
    effectiveContextFiles.reduce((sum, name) => {
      const f = files.find((item) => item.name === name);
      return sum + (f ? f.content.length : 0);
    }, 0) + (includeTerminal ? terminalStderr.length + terminalStdout.slice(-1000).length : 0);

  const toggleFile = (filename: string) => {
    setSelectedFiles((prev) =>
      prev.includes(filename) ? prev.filter((x) => x !== filename) : [...prev, filename]
    );
  };

  const handleSend = async (customPrompt?: string) => {
    const promptText = (customPrompt ?? input).trim();
    if (!promptText || sending) return;

    const userMsg: ChatItem = {
      id: `u_${Date.now()}`,
      role: "user",
      content: promptText,
    };
    const nextHistory = [...messages, userMsg];
    onMessagesChange(nextHistory);
    if (!customPrompt) setInput("");
    setSending(true);

    try {
      const res = await aiChat(workspaceId, {
        message: promptText,
        selected_files: effectiveContextFiles,
        active_file: activeFile,
        selection: selectionText,
        include_terminal: includeTerminal,
        terminal_stdout: terminalStdout,
        terminal_stderr: terminalStderr,
        diagnostics,
        sql_error: sqlError,
        history: nextHistory.slice(-6).map((m) => ({ role: m.role, content: m.content })),
        language_mode: uiLang,
      });
      setContextChars({ used: res.context_chars_used, budget: res.context_budget_chars });

      const aiMsg: ChatItem = {
        id: `a_${Date.now()}`,
        role: "assistant",
        content: res.reply,
        proposedEdit: res.proposed_edit,
        editDecision: null,
      };
      onMessagesChange((prev) => [...prev, aiMsg]);
    } catch {
      onMessagesChange((prev) => [
        ...prev,
        {
          id: `err_${Date.now()}`,
          role: "assistant",
          content: "AI assistant could not process this request right now.",
        },
      ]);
    } finally {
      setSending(false);
    }
  };

  const budgetPct = Math.min(
    100,
    Math.round(((contextChars.used || estimatedChars) / contextChars.budget) * 100)
  );

  return (
    <div className="flex h-full flex-col border-l border-indigo-100 bg-white">
      {/* Header */}
      <div className="border-b border-indigo-100 bg-gradient-to-r from-indigo-50/90 via-violet-50/60 to-cyan-50/70 px-3 py-2.5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-600 to-violet-600 text-white">
              <Bot className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-xs font-bold text-slate-900">AI Code &amp; SQL Assistant</h3>
              <p className="text-[10px] text-slate-500">All edits require your Accept/Reject</p>
            </div>
          </div>
          <Button
            type="button"
            variant="ai"
            size="sm"
            onClick={onTriggerAutoFix}
            disabled={autoFixing}
            className="h-7 px-2.5 text-[11px] gap-1"
            title="Inspect code, compiler errors, CLI stderr, and SQL errors to propose fix"
          >
            <Wrench className="h-3 w-3" />
            {autoFixing ? "Fixing..." : "Auto-Fix"}
          </Button>
        </div>
      </div>

      {/* File Context Window & CLI Access Controls */}
      <div className="border-b border-slate-200 bg-slate-50/70 px-3 py-2 space-y-2 text-[11px]">
        <div className="flex items-center justify-between">
          <span className="font-semibold text-slate-700 flex items-center gap-1">
            <FileCode2 className="h-3.5 w-3.5 text-indigo-600" />
            Context Window Files
          </span>
          <span className="text-[10px] text-slate-500">
            ~{contextChars.used || estimatedChars} / {contextChars.budget} chars
          </span>
        </div>

        <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
          <div
            className={`h-full rounded-full transition-all ${
              budgetPct > 85 ? "bg-amber-500" : "bg-gradient-to-r from-indigo-500 to-cyan-500"
            }`}
            style={{ width: `${budgetPct}%` }}
          />
        </div>

        <div className="flex flex-wrap gap-1">
          {files.map((f) => {
            const active = effectiveContextFiles.includes(f.name);
            return (
              <button
                key={f.name}
                type="button"
                onClick={() => toggleFile(f.name)}
                className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[10px] font-medium cursor-pointer transition-colors ${
                  active
                    ? "border-indigo-500 bg-indigo-600 text-white"
                    : "border-slate-200 bg-white text-slate-600 hover:bg-indigo-50"
                }`}
              >
                <FileText className="h-2.5 w-2.5" />
                {f.name}
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5">
          <label className="flex cursor-pointer items-center gap-1.5 text-[11px] font-medium text-slate-700">
            <input
              type="checkbox"
              checked={includeTerminal}
              onChange={(e) => setIncludeTerminal(e.target.checked)}
            />
            <Terminal className="h-3 w-3 text-cyan-700" />
            Read CLI Output &amp; Errors
          </label>
          {selectionRange && (
            <Badge variant="violet" className="text-[10px] py-0 px-1.5">
              Sel: L{selectionRange.startLine}-{selectionRange.endLine}
            </Badge>
          )}
        </div>

        {/* One-Click Prompt Helpers */}
        <div className="flex flex-wrap gap-1 pt-0.5">
          <button
            type="button"
            onClick={() =>
              handleSend(
                `Add clean documentation / Javadoc comments to ${activeFile || "the active file"} and explain key methods.`
              )
            }
            disabled={sending}
            className="rounded border border-indigo-200 bg-white px-2 py-0.5 text-[10px] font-medium text-indigo-700 hover:bg-indigo-50 cursor-pointer"
          >
            + Document Code
          </button>
          <button
            type="button"
            onClick={() =>
              handleSend("Analyze the latest terminal / SQL / compiler errors and tell me why they happened.")
            }
            disabled={sending}
            className="rounded border border-cyan-200 bg-white px-2 py-0.5 text-[10px] font-medium text-cyan-800 hover:bg-cyan-50 cursor-pointer"
          >
            Diagnose CLI Error
          </button>
        </div>
      </div>

      {/* Chat Messages */}
      <div className="flex-1 overflow-y-auto p-3 space-y-3 bg-[#f8f9fc]">
        {messages.length === 0 && (
          <div className="rounded-xl border border-dashed border-indigo-200 bg-white p-4 text-xs text-slate-600 space-y-2">
            <div className="font-semibold text-indigo-900 flex items-center gap-1.5">
              <Sparkles className="h-3.5 w-3.5 text-indigo-600" />
              Ready to assist with {activeFile || "your workspace"}
            </div>
            <p className="leading-relaxed text-[11px] text-slate-500">
              Ask questions about selected files, inspect terminal errors, request documentation
              comments, or use Auto-Fix. Any code modifications always show a Diff preview for you
              to Accept or Reject.
            </p>
          </div>
        )}

        {messages.map((msg) => (
          <div
            key={msg.id}
            className={`rounded-xl p-3 text-xs leading-relaxed ${
              msg.role === "user"
                ? "ml-4 bg-gradient-to-r from-indigo-600 to-violet-600 text-white shadow-xs"
                : "mr-2 border border-slate-200 bg-white text-slate-800 shadow-2xs"
            }`}
          >
            <div className="whitespace-pre-wrap break-words">{msg.content}</div>

            {msg.proposedEdit && (
              <div className="mt-2.5 rounded-lg border border-indigo-200 bg-indigo-50/60 p-2.5 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-indigo-900 flex items-center gap-1">
                    <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                    {msg.proposedEdit.action_label} ({msg.proposedEdit.target_file})
                  </span>
                  {msg.editDecision && (
                    <Badge variant={msg.editDecision === "accepted" ? "success" : "outline"}>
                      {msg.editDecision}
                    </Badge>
                  )}
                </div>
                {msg.proposedEdit.explanation && (
                  <p className="text-[11px] text-slate-600">{msg.proposedEdit.explanation}</p>
                )}
                {!msg.editDecision && (
                  <div className="flex items-center gap-2 pt-1">
                    <Button
                      type="button"
                      size="sm"
                      variant="success"
                      onClick={() => onReviewProposedEdit(msg.id, msg.proposedEdit!)}
                      className="h-7 px-2.5 text-[11px] gap-1"
                    >
                      <Check className="h-3 w-3" />
                      Preview Diff &amp; Accept
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => onRejectInlineEdit(msg.id)}
                      className="h-7 px-2 text-[11px] gap-1"
                    >
                      <X className="h-3 w-3" />
                      Reject
                    </Button>
                  </div>
                )}
              </div>
            )}
          </div>
        ))}
        {sending && (
          <div className="mr-4 rounded-xl border border-indigo-100 bg-white p-3 text-xs text-indigo-600">
            Analyzing selected files &amp; terminal context...
          </div>
        )}
      </div>

      {/* Chat Input */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          handleSend();
        }}
        className="border-t border-slate-200 bg-white p-2.5 space-y-2"
      >
        <Textarea
          rows={2}
          placeholder="Ask about selected files, SQL tables, docs, or CLI errors..."
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              handleSend();
            }
          }}
          className="min-h-[54px] text-xs"
        />
        <div className="flex items-center justify-between">
          <span className="text-[10px] text-slate-400">
            Context: {effectiveContextFiles.length} file(s)
          </span>
          <Button type="submit" size="sm" disabled={sending || !input.trim()} className="h-7 px-3 text-xs gap-1">
            <Send className="h-3 w-3" />
            Ask AI
          </Button>
        </div>
      </form>
    </div>
  );
}
