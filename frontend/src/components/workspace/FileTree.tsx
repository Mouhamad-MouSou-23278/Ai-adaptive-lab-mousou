"use client";

import { useState } from "react";
import { Check, Database, FileCode, FileText, Pencil, Play, Plus, Trash2, X } from "lucide-react";
import { FileInfo } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

interface FileTreeProps {
  files: FileInfo[];
  activeFile: string | null;
  startFile: string;
  maxFiles: number;
  totalBytes: number;
  allowedExtensions?: string[];
  onSelect: (filename: string) => void;
  onCreate: (filename: string) => Promise<void>;
  onRename: (oldName: string, newName: string) => Promise<void>;
  onDelete: (filename: string) => Promise<void>;
  onQuickRunSql?: (filename: string) => void;
}

export function FileTree({
  files,
  activeFile,
  startFile,
  maxFiles,
  totalBytes,
  allowedExtensions,
  onSelect,
  onCreate,
  onRename,
  onDelete,
  onQuickRunSql,
}: FileTreeProps) {
  const [creating, setCreating] = useState(false);
  const [newName, setNewName] = useState("");
  const [renamingFile, setRenamingFile] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const [error, setError] = useState<string | null>(null);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const trimmed = newName.trim();
    if (!trimmed) return;
    try {
      await onCreate(trimmed);
      setNewName("");
      setCreating(false);
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(msg || "Failed to create file.");
    }
  };

  const handleRenameSubmit = async (oldName: string) => {
    setError(null);
    const trimmed = renameValue.trim();
    if (!trimmed || trimmed === oldName) {
      setRenamingFile(null);
      return;
    }
    try {
      await onRename(oldName, trimmed);
      setRenamingFile(null);
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(msg || "Failed to rename file.");
    }
  };

  const getIcon = (name: string) => {
    if (name.toLowerCase().endsWith(".sql")) {
      return <Database className="h-4 w-4 text-cyan-600 shrink-0" />;
    }
    if (
      name.endsWith(".java") ||
      name.endsWith(".py") ||
      name.endsWith(".cpp") ||
      name.endsWith(".cc") ||
      name.endsWith(".h") ||
      name.endsWith(".js")
    ) {
      return <FileCode className="h-4 w-4 text-indigo-600 shrink-0" />;
    }
    return <FileText className="h-4 w-4 text-slate-500 shrink-0" />;
  };

  return (
    <div className="flex h-full flex-col border-r border-slate-200 bg-white">
      <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50/70 px-3 py-2.5">
        <span className="text-xs font-bold uppercase tracking-wider text-indigo-700">
          Explorer
        </span>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => {
            setCreating((v) => !v);
            setError(null);
          }}
          title="New File"
          className="h-7 px-2 gap-1 text-xs"
        >
          <Plus className="h-3.5 w-3.5" />
          New
        </Button>
      </div>

      {creating && (
        <form onSubmit={handleCreate} className="border-b border-slate-200 p-2 space-y-1.5 bg-indigo-50/40">
          <Input
            placeholder="e.g. Student.java or queries.sql"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            autoFocus
            className="h-8 text-xs"
          />
          {allowedExtensions && allowedExtensions.length > 0 && (
            <div className="text-[10px] text-slate-500">
              Allowed: {allowedExtensions.join(", ")}
            </div>
          )}
          <div className="flex gap-1.5">
            <Button type="submit" size="sm" className="h-7 text-xs flex-1">
              Create
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="h-7 text-xs"
              onClick={() => {
                setCreating(false);
                setError(null);
              }}
            >
              Cancel
            </Button>
          </div>
        </form>
      )}

      {error && (
        <div className="border-b border-rose-200 bg-rose-50 px-3 py-1.5 text-[11px] text-rose-700">
          {error}
        </div>
      )}

      <div className="flex-1 overflow-y-auto py-1">
        {files.map((file) => {
          const isActive = file.name === activeFile;
          const isStart = file.name === startFile;
          const isSql = file.name.toLowerCase().endsWith(".sql");
          const isRenaming = renamingFile === file.name;

          if (isRenaming) {
            return (
              <div key={file.name} className="flex items-center gap-1 px-2 py-1 bg-indigo-50/40">
                <Input
                  value={renameValue}
                  onChange={(e) => setRenameValue(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") handleRenameSubmit(file.name);
                    if (e.key === "Escape") setRenamingFile(null);
                  }}
                  autoFocus
                  className="h-7 text-xs"
                />
                <button
                  type="button"
                  onClick={() => handleRenameSubmit(file.name)}
                  className="p-1 text-emerald-600 hover:bg-emerald-50 rounded cursor-pointer"
                >
                  <Check className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => setRenamingFile(null)}
                  className="p-1 text-slate-400 hover:bg-slate-100 rounded cursor-pointer"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            );
          }

          return (
            <div
              key={file.name}
              onClick={() => onSelect(file.name)}
              className={`group flex cursor-pointer items-center justify-between px-3 py-1.5 text-sm transition-colors ${
                isActive
                  ? "bg-indigo-50/90 font-semibold text-indigo-900 border-l-3 border-indigo-600"
                  : "text-slate-600 hover:bg-slate-50"
              }`}
            >
              <div className="flex items-center gap-2 truncate">
                {getIcon(file.name)}
                <span className="truncate">{file.name}</span>
                {isStart && (
                  <span className="rounded bg-indigo-100 px-1.5 py-0.2 text-[10px] font-semibold text-indigo-700">
                    entry
                  </span>
                )}
              </div>
              <div className="flex items-center gap-0.5 opacity-0 group-hover:opacity-100">
                {isSql && onQuickRunSql && (
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      onQuickRunSql(file.name);
                    }}
                    title="Execute SQL File"
                    className="p-1 text-cyan-600 hover:text-cyan-800 cursor-pointer"
                  >
                    <Play className="h-3 w-3" />
                  </button>
                )}
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    setRenamingFile(file.name);
                    setRenameValue(file.name);
                    setError(null);
                  }}
                  title="Rename file"
                  className="p-1 text-slate-400 hover:text-slate-800 cursor-pointer"
                >
                  <Pencil className="h-3 w-3" />
                </button>
                {!isStart && (
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      onDelete(file.name);
                    }}
                    title="Delete file"
                    className="p-1 text-slate-400 hover:text-rose-600 cursor-pointer"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                )}
              </div>
            </div>
          );
        })}
        {files.length === 0 && (
          <p className="px-3 py-4 text-xs text-slate-400">No files in workspace.</p>
        )}
      </div>

      <div className="border-t border-slate-200 bg-slate-50 px-3 py-2 text-[11px] text-slate-500 flex justify-between">
        <span>
          {files.length} / {maxFiles} files
        </span>
        <span>{(totalBytes / 1024).toFixed(1)} KB</span>
      </div>
    </div>
  );
}
