"use client";

import Link from "next/link";
import { LabWizard } from "@/components/instructor/LabWizard";
import { Button } from "@/components/ui/button";

export default function LabSetupPage() {
  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white px-6 py-4 flex items-center justify-between">
        <h1 className="text-lg font-semibold text-slate-900">Instructor Lab Setup Wizard</h1>
        <Link href="/dashboard">
          <Button variant="outline" size="sm">
            Back to Dashboard
          </Button>
        </Link>
      </header>
      <main className="p-6">
        <LabWizard />
      </main>
    </div>
  );
}
