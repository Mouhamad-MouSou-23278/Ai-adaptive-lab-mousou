"use client";

import { useState } from "react";
import { Check, Palette } from "lucide-react";
import { THEMES, useThemeStore } from "@/lib/theme";

export function ThemeSwitcher({ compact = false }: { compact?: boolean }) {
  const { theme, setTheme } = useThemeStore();
  const [open, setOpen] = useState(false);

  const active = THEMES.find((t) => t.id === theme) || THEMES[0];

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        title={`Theme: ${active.label}`}
        className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 shadow-2xs transition-colors hover:border-indigo-300 hover:bg-indigo-50/50 cursor-pointer"
      >
        <span
          className="h-3.5 w-3.5 rounded-full border border-slate-300 shrink-0"
          style={{
            background: `linear-gradient(135deg, ${active.swatchBg} 50%, ${active.swatchAccent} 50%)`,
          }}
        />
        {!compact && <span className="hidden lg:inline">{active.label}</span>}
        {compact && <Palette className="h-3.5 w-3.5 text-slate-500" />}
      </button>

      {open && (
        <>
          <div className="fixed inset-0 z-30" onClick={() => setOpen(false)} />
          <div className="absolute right-0 mt-2 w-64 rounded-xl border border-slate-200 bg-white p-2 shadow-xl z-40">
            <div className="px-2 py-1 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              UI Theme
            </div>
            <div className="mt-1 space-y-1">
              {THEMES.map((t) => {
                const isSelected = t.id === theme;
                return (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => {
                      setTheme(t.id);
                      setOpen(false);
                    }}
                    className={`flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-xs transition-colors cursor-pointer ${
                      isSelected
                        ? "bg-indigo-50 text-indigo-800 border border-indigo-200"
                        : "hover:bg-slate-50 text-slate-700 border border-transparent"
                    }`}
                  >
                    <span
                      className="h-5 w-5 rounded-full border border-slate-300 shrink-0 shadow-2xs"
                      style={{
                        background: `linear-gradient(135deg, ${t.swatchBg} 50%, ${t.swatchAccent} 50%)`,
                      }}
                    />
                    <div className="flex-1 min-w-0">
                      <div className="font-semibold truncate">{t.label}</div>
                      <div className="text-[10px] text-slate-500 truncate">{t.description}</div>
                    </div>
                    {isSelected && <Check className="h-3.5 w-3.5 text-indigo-600 shrink-0" />}
                  </button>
                );
              })}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
