"use client";

import { DiffEditor } from "@monaco-editor/react";
import { Check, ShieldCheck, Sparkles, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

export interface DiffReviewPayload {
  title: string;
  targetFile: string;
  explanation: string;
  securityNotes?: string;
  improvements?: Array<{ category: string; title: string; description: string }>;
  originalCode: string;
  proposedCode: string;
  providerUsed?: string;
}

interface DiffReviewModalProps {
  review: DiffReviewPayload | null;
  theme?: "vs-dark" | "light";
  onAccept: (targetFile: string, newCode: string) => Promise<void>;
  onReject: () => void;
}

function detectLang(filename: string): string {
  const l = filename.toLowerCase();
  if (l.endsWith(".java")) return "java";
  if (l.endsWith(".sql")) return "sql";
  if (l.endsWith(".py")) return "python";
  if (l.endsWith(".cpp") || l.endsWith(".cc") || l.endsWith(".h")) return "cpp";
  if (l.endsWith(".js")) return "javascript";
  return "plaintext";
}

export function DiffReviewModal({
  review,
  theme = "vs-dark",
  onAccept,
  onReject,
}: DiffReviewModalProps) {
  if (!review) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 backdrop-blur-xs p-4">
      <div className="flex h-[84vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-indigo-200 bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-indigo-100 bg-gradient-to-r from-indigo-50 via-white to-cyan-50 px-5 py-3.5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-600 to-violet-600 text-white">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-sm font-bold text-slate-900">{review.title}</h3>
                <Badge variant="indigo">{review.targetFile}</Badge>
                {review.providerUsed && <Badge variant="outline">{review.providerUsed}</Badge>}
              </div>
              <p className="text-xs text-slate-600 mt-0.5">{review.explanation}</p>
            </div>
          </div>
          <Button variant="ghost" size="sm" onClick={onReject}>
            <X className="h-4 w-4" />
          </Button>
        </div>

        {(review.securityNotes || (review.improvements && review.improvements.length > 0)) && (
          <div className="border-b border-slate-200 bg-slate-50 px-5 py-2.5 space-y-1.5 text-xs">
            {review.securityNotes && (
              <div className="flex items-center gap-1.5 text-emerald-700 font-medium">
                <ShieldCheck className="h-4 w-4 shrink-0" />
                <span>{review.securityNotes}</span>
              </div>
            )}
            {review.improvements && review.improvements.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {review.improvements.map((imp, idx) => (
                  <div
                    key={idx}
                    className="rounded-lg border border-indigo-100 bg-white px-2.5 py-1 text-[11px]"
                  >
                    <span className="font-bold uppercase text-indigo-600 mr-1">
                      [{imp.category}]
                    </span>
                    <span className="font-semibold text-slate-800">{imp.title}:</span>{" "}
                    <span className="text-slate-600">{imp.description}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        <div className="flex-1 overflow-hidden bg-slate-950">
          <DiffEditor
            height="100%"
            language={detectLang(review.targetFile)}
            original={review.originalCode}
            modified={review.proposedCode}
            theme={theme}
            options={{
              readOnly: true,
              renderSideBySide: true,
              minimap: { enabled: false },
              fontSize: 13,
              scrollBeyondLastLine: false,
            }}
          />
        </div>

        <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50 px-5 py-3">
          <span className="text-xs text-slate-500">
            Student approval required: review changes on the right before modifying your file.
          </span>
          <div className="flex items-center gap-2.5">
            <Button type="button" variant="outline" onClick={onReject} className="gap-1.5">
              <X className="h-4 w-4" />
              Reject Changes
            </Button>
            <Button
              type="button"
              variant="success"
              onClick={() => onAccept(review.targetFile, review.proposedCode)}
              className="gap-1.5"
            >
              <Check className="h-4 w-4" />
              Accept &amp; Apply to {review.targetFile}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
