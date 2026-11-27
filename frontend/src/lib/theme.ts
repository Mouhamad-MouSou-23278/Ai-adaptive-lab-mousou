import { create } from "zustand";

export type AppTheme =
  | "academic-indigo"
  | "dark-obsidian"
  | "emerald-lablight"
  | "warm-paper";

export interface ThemeMeta {
  id: AppTheme;
  label: string;
  description: string;
  swatchBg: string;
  swatchAccent: string;
  isDark: boolean;
}

export const THEMES: ThemeMeta[] = [
  {
    id: "academic-indigo",
    label: "Academic Indigo",
    description: "Crisp university studio with indigo & cyan accents",
    swatchBg: "#f4f6fb",
    swatchAccent: "#4f46e5",
    isDark: false,
  },
  {
    id: "dark-obsidian",
    label: "Dark Obsidian IDE",
    description: "Low-glare midnight developer workspace",
    swatchBg: "#0b1120",
    swatchAccent: "#38bdf8",
    isDark: true,
  },
  {
    id: "emerald-lablight",
    label: "Emerald Lablight",
    description: "Fresh scientific canvas with emerald tones",
    swatchBg: "#f0fdf7",
    swatchAccent: "#059669",
    isDark: false,
  },
  {
    id: "warm-paper",
    label: "Warm Paper",
    description: "Scholarly cream parchment for focused reading",
    swatchBg: "#fbf8f3",
    swatchAccent: "#b45309",
    isDark: false,
  },
];

const STORAGE_KEY = "labcloud_theme";

function applyThemeToDom(theme: AppTheme) {
  if (typeof document !== "undefined") {
    document.documentElement.setAttribute("data-theme", theme);
  }
}

interface ThemeState {
  theme: AppTheme;
  setTheme: (theme: AppTheme) => void;
  initTheme: () => void;
}

export const useThemeStore = create<ThemeState>((set) => ({
  theme: "academic-indigo",
  setTheme: (theme) => {
    if (typeof window !== "undefined") {
      localStorage.setItem(STORAGE_KEY, theme);
    }
    applyThemeToDom(theme);
    set({ theme });
  },
  initTheme: () => {
    if (typeof window === "undefined") return;
    const saved = localStorage.getItem(STORAGE_KEY) as AppTheme | null;
    const valid = THEMES.some((t) => t.id === saved) ? (saved as AppTheme) : "academic-indigo";
    applyThemeToDom(valid);
    set({ theme: valid });
  },
}));
