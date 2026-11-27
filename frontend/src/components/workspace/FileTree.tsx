"use client";

import { useState } from "react";
import { FileCode, FileText, Plus, Trash2 } from "lucide-react";
import { FileInfo } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

interface FileTreeProps {
  files: FileInfo[];
  activeFile: string | null;
  onSelect: (filename: string) => void;
  onCreate: (filename: string) => Promise<void>;
  onDelete: (filename: string) => Promise<void>;
}

export function FileTree({
  files,
  activeFile,
  onSelect,
  onCreate,
  onDelete,
}: FileTreeProps) {
  const [creating, setCreating] = useState(false);
  const [newName, setNewName] = useState("");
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

  const getIcon = (name: string) => {
    if (name.endsWith(".java") || name.endsWith(".py") || name.endsWith(".cpp") || name.endsWith(".js")) {
      return <FileCode className="h-4 w-4 text-sky-600 shrink-0" />;
    }
    return <FileText className="h-4 w-4 text-slate-500 shrink-0" />;
  };

  return (
    <div className="flex h-full flex-col border-r border-slate-200 bg-white">
      <div className="flex items-center justify-between border-b border-slate-200 px-3 py-2.5">
        <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
          Workspace Files
        </span>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => setCreating((v) => !v)}
          title="New File"
          className="h-7 px-2"
        >
          <Plus className="h-4 w-4" />
        </Button>
      </div>

      {creating && (
        <form onSubmit={handleCreate} className="border-b border-slate-200 p-2 space-y-1.5 bg-slate-50">
          <Input
            placeholder="e.g. Helper.java"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            autoFocus
            className="h-8 text-xs"
          />
          {error && <p className="text-xs text-red-600">{error}</p>}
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

      <div className="flex-1 overflow-y-auto py-1">
        {files.map((file) => {
          const isActive = file.name === activeFile;
          return (
            <div
              key={file.name}
              onClick={() => onSelect(file.name)}
              className={`group flex cursor-pointer items-center justify-between px-3 py-1.5 text-sm ${
                isActive
                  ? "bg-slate-100 font-medium text-slate-900"
                  : "text-slate-600 hover:bg-slate-50"
              }`}
            >
              <div className="flex items-center gap-2 truncate">
                {getIcon(file.name)}
                <span className="truncate">{file.name}</span>
              </div>
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  onDelete(file.name);
                }}
                title="Delete file"
                className="opacity-0 group-hover:opacity-100 text-slate-400 hover:text-red-600 p-0.5"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          );
        })}
        {files.length === 0 && (
          <p className="px-3 py-4 text-xs text-slate-400">No files in workspace.</p>
        )}
      </div>
    </div>
  );
}
