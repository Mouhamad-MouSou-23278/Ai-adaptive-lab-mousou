"use client";

import { useEffect, useRef } from "react";
import Editor, { OnMount } from "@monaco-editor/react";

interface MonacoEditorProps {
  filename: string;
  value: string;
  onChange: (value: string) => void;
  onSave: () => void;
  jumpToLine?: { line: number; column: number } | null;
  theme?: "vs-dark" | "light";
}

function detectLanguage(filename: string): string {
  const lower = filename.toLowerCase();
  if (lower.endsWith(".java")) return "java";
  if (lower.endsWith(".py")) return "python";
  if (
    lower.endsWith(".cpp") ||
    lower.endsWith(".cc") ||
    lower.endsWith(".h") ||
    lower.endsWith(".hpp")
  ) {
    return "cpp";
  }
  if (lower.endsWith(".js") || lower.endsWith(".mjs") || lower.endsWith(".cjs")) {
    return "javascript";
  }
  if (lower.endsWith(".json")) return "json";
  if (lower.endsWith(".md")) return "markdown";
  return "plaintext";
}

export function MonacoEditor({
  filename,
  value,
  onChange,
  onSave,
  jumpToLine,
  theme = "vs-dark",
}: MonacoEditorProps) {
  const editorRef = useRef<Parameters<OnMount>[0] | null>(null);
  const onSaveRef = useRef(onSave);

  useEffect(() => {
    onSaveRef.current = onSave;
  }, [onSave]);

  const handleMount: OnMount = (editor, monaco) => {
    editorRef.current = editor;
    editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyS, () => {
      onSaveRef.current();
    });
  };

  useEffect(() => {
    if (jumpToLine && editorRef.current) {
      editorRef.current.revealLineInCenter(jumpToLine.line);
      editorRef.current.setPosition({
        lineNumber: jumpToLine.line,
        column: jumpToLine.column || 1,
      });
      editorRef.current.focus();
    }
  }, [jumpToLine]);

  return (
    <Editor
      height="100%"
      language={detectLanguage(filename)}
      value={value}
      theme={theme}
      onChange={(val) => onChange(val ?? "")}
      onMount={handleMount}
      options={{
        minimap: { enabled: false },
        fontSize: 14,
        automaticLayout: true,
        tabSize: 4,
        scrollBeyondLastLine: false,
        padding: { top: 12 },
      }}
    />
  );
}
