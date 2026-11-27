"use client";

import { ClarificationQuestion } from "@/lib/api";
import { Label } from "@/components/ui/label";

interface ClarificationFormProps {
  questions: ClarificationQuestion[];
  answers: Record<string, string | string[]>;
  onAnswerChange: (questionId: string, value: string | string[]) => void;
}

export function ClarificationForm({
  questions,
  answers,
  onAnswerChange,
}: ClarificationFormProps) {
  if (questions.length === 0) {
    return (
      <p className="text-sm text-slate-500">
        No clarification questions needed. Your configuration is ready for review.
      </p>
    );
  }

  return (
    <div className="space-y-4">
      {questions.map((q) => {
        const current = answers[q.id];

        if (q.type === "checkbox") {
          const selected = Array.isArray(current) ? current : [];
          return (
            <div key={q.id} className="space-y-2 rounded-md border border-slate-200 p-3">
              <Label>{q.question}</Label>
              <div className="space-y-1.5 pt-1">
                {q.options.map((opt) => (
                  <label key={opt} className="flex items-center gap-2 text-sm text-slate-700">
                    <input
                      type="checkbox"
                      checked={selected.includes(opt)}
                      onChange={(e) => {
                        if (e.target.checked) {
                          onAnswerChange(q.id, [...selected, opt]);
                        } else {
                          onAnswerChange(
                            q.id,
                            selected.filter((x) => x !== opt)
                          );
                        }
                      }}
                    />
                    {opt}
                  </label>
                ))}
              </div>
            </div>
          );
        }

        if (q.type === "radio" || q.type === "boolean") {
          const opts = q.type === "boolean" && q.options.length === 0 ? ["Yes", "No"] : q.options;
          return (
            <div key={q.id} className="space-y-2 rounded-md border border-slate-200 p-3">
              <Label>{q.question}</Label>
              <div className="flex flex-wrap gap-4 pt-1">
                {opts.map((opt) => (
                  <label key={opt} className="flex items-center gap-2 text-sm text-slate-700">
                    <input
                      type="radio"
                      name={q.id}
                      checked={current === opt}
                      onChange={() => onAnswerChange(q.id, opt)}
                    />
                    {opt}
                  </label>
                ))}
              </div>
            </div>
          );
        }

        // Default: select dropdown (never freeform chat)
        return (
          <div key={q.id} className="space-y-2 rounded-md border border-slate-200 p-3">
            <Label htmlFor={q.id}>{q.question}</Label>
            <select
              id={q.id}
              value={typeof current === "string" ? current : ""}
              onChange={(e) => onAnswerChange(q.id, e.target.value)}
              className="mt-1 flex h-9 w-full rounded-md border border-slate-300 bg-white px-3 text-sm"
            >
              <option value="">Select an option...</option>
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
  );
}
