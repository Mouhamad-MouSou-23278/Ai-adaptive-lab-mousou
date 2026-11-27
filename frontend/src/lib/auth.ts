import { create } from "zustand";
import { getMe, User } from "./api";

interface AuthState {
  user: User | null;
  token: string | null;
  loading: boolean;
  setAuth: (token: string, user: User) => void;
  loadUser: () => Promise<void>;
  logout: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  token: typeof window !== "undefined" ? localStorage.getItem("token") : null,
  loading: true,
  setAuth: (token, user) => {
    localStorage.setItem("token", token);
    set({ token, user, loading: false });
  },
  loadUser: async () => {
    const token = typeof window !== "undefined" ? localStorage.getItem("token") : null;
    if (!token) {
      set({ user: null, token: null, loading: false });
      return;
    }
    try {
      const user = await getMe();
      set({ user, token, loading: false });
    } catch {
      localStorage.removeItem("token");
      set({ user: null, token: null, loading: false });
    }
  },
  logout: () => {
    localStorage.removeItem("token");
    set({ user: null, token: null, loading: false });
  },
}));
