import { create } from "zustand";

export type AppTheme =
  | "emerald-lablight"
  | "warm-paper"
  | "academic-indigo"
  | "dark-obsidian";

export type UILanguage = "en" | "ar" | "bilingual";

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
    id: "emerald-lablight",
    label: "Eye-Care Sage",
    description: "Soft sage green & low-glare studio canvas",
    swatchBg: "#f2f7f4",
    swatchAccent: "#059669",
    isDark: false,
  },
  {
    id: "warm-paper",
    label: "Warm Paper",
    description: "Comfortable ivory parchment for presentation",
    swatchBg: "#faf6ee",
    swatchAccent: "#b45309",
    isDark: false,
  },
  {
    id: "academic-indigo",
    label: "Clean Academic",
    description: "Crisp sky slate with calm indigo accents",
    swatchBg: "#f5f7fb",
    swatchAccent: "#4f46e5",
    isDark: false,
  },
  {
    id: "dark-obsidian",
    label: "Calm Obsidian IDE",
    description: "Restful dark midnight developer mode",
    swatchBg: "#0d1321",
    swatchAccent: "#38bdf8",
    isDark: true,
  },
];

const THEME_KEY = "labcloud_theme_v2";
const LANG_KEY = "labcloud_ui_lang";

function applyThemeToDom(theme: AppTheme) {
  if (typeof document !== "undefined") {
    document.documentElement.setAttribute("data-theme", theme);
  }
}

interface ThemeState {
  theme: AppTheme;
  uiLang: UILanguage;
  setTheme: (theme: AppTheme) => void;
  setUiLang: (lang: UILanguage) => void;
  initTheme: () => void;
}

export const useThemeStore = create<ThemeState>((set) => ({
  theme: "emerald-lablight",
  uiLang: "bilingual",
  setTheme: (theme) => {
    if (typeof window !== "undefined") {
      localStorage.setItem(THEME_KEY, theme);
    }
    applyThemeToDom(theme);
    set({ theme });
  },
  setUiLang: (uiLang) => {
    if (typeof window !== "undefined") {
      localStorage.setItem(LANG_KEY, uiLang);
    }
    set({ uiLang });
  },
  initTheme: () => {
    if (typeof window === "undefined") return;
    const saved = localStorage.getItem(THEME_KEY) as AppTheme | null;
    const validTheme = THEMES.some((t) => t.id === saved) ? (saved as AppTheme) : "emerald-lablight";
    const savedLang = localStorage.getItem(LANG_KEY) as UILanguage | null;
    const validLang: UILanguage =
      savedLang === "en" || savedLang === "ar" || savedLang === "bilingual"
        ? savedLang
        : "bilingual";
    applyThemeToDom(validTheme);
    set({ theme: validTheme, uiLang: validLang });
  },
}));
