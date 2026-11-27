"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuthStore } from "@/lib/auth";
import { AppShell } from "@/components/layout/AppShell";
import { LabWizard } from "@/components/instructor/LabWizard";

export default function LabSetupPage() {
  const router = useRouter();
  const { user, loading } = useAuthStore();

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    }
  }, [loading, user, router]);

  return (
    <AppShell
      title="Instructor Lab Setup Wizard"
      subtitle="Use the AI Configuration Extractor or select approved template controls directly. Backend validation enforces all Docker security boundaries."
    >
      <LabWizard />
    </AppShell>
  );
}
