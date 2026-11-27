"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useAuthStore } from "@/lib/auth";
import { useThemeStore } from "@/lib/theme";

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(() => new QueryClient());
  const loadUser = useAuthStore((s) => s.loadUser);
  const initTheme = useThemeStore((s) => s.initTheme);

  useEffect(() => {
    initTheme();
    loadUser();
  }, [initTheme, loadUser]);

  return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
}
