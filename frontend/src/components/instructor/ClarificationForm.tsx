"use client";

import { ClarificationQuestion } from "@/lib/api";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";

interface ClarificationFormProps {
  questions: ClarificationQuestion[];
  answers: Record<string, string | string[]>;
  onAnswerChange: (questionId: string, field: string, value: string | string[]) => void;
}

export function ClarificationForm({
  questions,
  answers,
  onAnswerChange,
}: ClarificationFormProps) {
  if (questions.length === 0) {
    return null;
  }

  return (
    <div className="space-y-3 rounded-xl border border-amber-200 bg-gradient-to-br from-amber-50/80 to-orange-50/40 p-4">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-bold uppercase tracking-wider text-amber-800">
          AI Clarification Questions ({questions.length})
        </span>
        <span className="text-xs text-amber-700">
          Answer below to complete &amp; validate the lab template
        </span>
      </div>

      <div className="space-y-3">
        {questions.map((q) => {
          const current = answers[q.id];

          if (q.type === "text") {
            const val = typeof current === "string" ? current : "";
            const isMultiline = q.field === "init_sql";
            return (
              <div
                key={q.id}
                className="space-y-2 rounded-lg border border-amber-200/70 bg-white p-3.5 shadow-2xs"
              >
                <Label htmlFor={q.id} className="text-slate-900">
                  {q.question}
                </Label>
                {isMultiline ? (
                  <Textarea
                    id={q.id}
                    rows={3}
                    placeholder={q.placeholder || "Optional starter SQL..."}
                    value={val}
                    onChange={(e) => onAnswerChange(q.id, q.field, e.target.value)}
                    className="font-mono text-xs"
                  />
                ) : (
                  <Input
                    id={q.id}
                    placeholder={q.placeholder || "Type your answer..."}
                    value={val}
                    onChange={(e) => onAnswerChange(q.id, q.field, e.target.value)}
                  />
                )}
              </div>
            );
          }

          if (q.type === "checkbox") {
            const selected = Array.isArray(current) ? current : [];
            return (
              <div
                key={q.id}
                className="space-y-2 rounded-lg border border-amber-200/70 bg-white p-3.5 shadow-2xs"
              >
                <Label className="text-slate-900">{q.question}</Label>
                <div className="flex flex-wrap gap-2 pt-1">
                  {q.options.map((opt) => {
                    const checked = selected.includes(opt);
                    return (
                      <label
                        key={opt}
                        className={`flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-1.5 text-xs font-medium transition-all ${
                          checked
                            ? "border-indigo-600 bg-indigo-600 text-white shadow-xs"
                            : "border-slate-200 bg-slate-50 text-slate-700 hover:bg-indigo-50"
                        }`}
                      >
                        <input
                          type="checkbox"
                          className="sr-only"
                          checked={checked}
                          onChange={(e) => {
                            if (e.target.checked) {
                              onAnswerChange(q.id, q.field, [...selected, opt]);
                            } else {
                              onAnswerChange(
                                q.id,
                                q.field,
                                selected.filter((x) => x !== opt)
                              );
                            }
                          }}
                        />
                        {opt}
                      </label>
                    );
                  })}
                </div>
              </div>
            );
          }

          if (q.type === "radio" || q.type === "boolean") {
            const opts =
              q.type === "boolean" && q.options.length === 0 ? ["Yes", "No"] : q.options;
            return (
              <div
                key={q.id}
                className="space-y-2 rounded-lg border border-amber-200/70 bg-white p-3.5 shadow-2xs"
              >
                <Label className="text-slate-900">{q.question}</Label>
                <div className="flex flex-wrap gap-2 pt-1">
                  {opts.map((opt) => {
                    const active = current === opt;
                    const displayLabel =
                      opt === "True" ? "Yes" : opt === "False" ? "No" : opt;
                    return (
                      <label
                        key={opt}
                        className={`flex cursor-pointer items-center gap-2 rounded-lg border px-3.5 py-1.5 text-xs font-medium transition-all ${
                          active
                            ? "border-indigo-600 bg-indigo-600 text-white shadow-xs"
                            : "border-slate-200 bg-slate-50 text-slate-700 hover:bg-indigo-50"
                        }`}
                      >
                        <input
                          type="radio"
                          name={q.id}
                          className="sr-only"
                          checked={active}
                          onChange={() => onAnswerChange(q.id, q.field, opt)}
                        />
                        {displayLabel}
                      </label>
                    );
                  })}
                </div>
              </div>
            );
          }

          return (
            <div
              key={q.id}
              className="space-y-2 rounded-lg border border-amber-200/70 bg-white p-3.5 shadow-2xs"
            >
              <Label htmlFor={q.id} className="text-slate-900">
                {q.question}
              </Label>
              <select
                id={q.id}
                value={typeof current === "string" ? current : ""}
                onChange={(e) => onAnswerChange(q.id, q.field, e.target.value)}
                className="flex h-9 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
              >
                <option value="">Choose an approved option...</option>
                {q.options.map((opt) => (
                  <option key={opt} value={opt}>
                    {opt}
                  </option>
                ))}
              </select>
            </div>
          );
        })}
      </div>
    </div>
  );
}
