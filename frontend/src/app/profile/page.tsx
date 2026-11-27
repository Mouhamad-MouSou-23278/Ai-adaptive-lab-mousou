"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Palette, ShieldCheck, UserCircle2 } from "lucide-react";
import { getLearnerProfile, LearnerProfile, updateLearnerProfile } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { AppShell } from "@/components/layout/AppShell";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import { THEMES, useThemeStore } from "@/lib/theme";

type ProfileDraft = Omit<LearnerProfile, "id" | "user_id">;

function ProfileEditorForm({ initial }: { initial: LearnerProfile }) {
  const queryClient = useQueryClient();
  const [form, setForm] = useState<ProfileDraft>({
    experience_level: initial.experience_level,
    preferred_explanation_style: initial.preferred_explanation_style,
    preferred_hint_style: initial.preferred_hint_style,
    goals: initial.goals,
    daily_target_minutes: initial.daily_target_minutes,
    privacy_acknowledged: initial.privacy_acknowledged,
  });
  const [savedBanner, setSavedBanner] = useState(false);

  const saveMut = useMutation({
    mutationFn: (payload: ProfileDraft) => updateLearnerProfile(payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["learner-profile"] });
      setSavedBanner(true);
      setTimeout(() => setSavedBanner(false), 3000);
    },
  });

  return (
    <Card className="border-indigo-100/80">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <UserCircle2 className="h-4.5 w-4.5 text-indigo-600" />
          Learning Preferences &amp; Pedagogical Settings
        </CardTitle>
      </CardHeader>
      <CardContent>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            saveMut.mutate(form);
          }}
          className="space-y-4"
        >
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="space-y-1.5">
              <Label>Experience Level</Label>
              <select
                value={form.experience_level}
                onChange={(e) =>
                  setForm({
                    ...form,
                    experience_level: e.target.value as ProfileDraft["experience_level"],
                  })
                }
                className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-3 text-sm"
              >
                <option value="beginner">Beginner</option>
                <option value="intermediate">Intermediate</option>
                <option value="advanced">Advanced</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <Label>Explanation Style</Label>
              <select
                value={form.preferred_explanation_style}
                onChange={(e) =>
                  setForm({
                    ...form,
                    preferred_explanation_style: e.target
                      .value as ProfileDraft["preferred_explanation_style"],
                  })
                }
                className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-3 text-sm"
              >
                <option value="step_by_step">Step-by-Step</option>
                <option value="code_first">Code First</option>
                <option value="visual_analogy">Visual Analogy</option>
                <option value="concise">Concise Summary</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <Label>Tutor Hint Style</Label>
              <select
                value={form.preferred_hint_style}
                onChange={(e) =>
                  setForm({
                    ...form,
                    preferred_hint_style: e.target.value as ProfileDraft["preferred_hint_style"],
                  })
                }
                className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-3 text-sm"
              >
                <option value="guided_socratic">Guided Socratic</option>
                <option value="concrete_example">Concrete Example</option>
                <option value="error_pointer">Compiler / Error Pointer</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
            <div className="sm:col-span-3 space-y-1.5">
              <Label>Learning Goals</Label>
              <Textarea
                rows={2}
                value={form.goals}
                onChange={(e) => setForm({ ...form, goals: e.target.value })}
              />
            </div>
            <div className="space-y-1.5">
              <Label>Daily Goal (mins)</Label>
              <Input
                type="number"
                min={10}
                max={360}
                value={form.daily_target_minutes}
                onChange={(e) =>
                  setForm({ ...form, daily_target_minutes: Number(e.target.value) || 45 })
                }
              />
            </div>
          </div>

          <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-4 space-y-2 text-xs text-slate-700">
            <div className="flex items-center gap-1.5 font-semibold text-emerald-900">
              <ShieldCheck className="h-4 w-4 text-emerald-600" />
              Privacy &amp; Data Minimization Notice
            </div>
            <p>
              LabCloud collects only strictly necessary educational telemetry (quiz answers, compiler diagnostics, SQL outcomes, and hint counts) to compute explainable BKT mastery and next-step guidance. No personality, sentiment, or cross-student comparison is stored or exposed to other learners.
            </p>
            <label className="flex items-center gap-2 font-medium text-slate-900 cursor-pointer">
              <input
                type="checkbox"
                checked={form.privacy_acknowledged}
                onChange={(e) => setForm({ ...form, privacy_acknowledged: e.target.checked })}
              />
              I acknowledge the learning analytics privacy policy.
            </label>
          </div>

          <div className="flex items-center justify-between">
            {savedBanner ? (
              <span className="inline-flex items-center gap-1.5 text-xs font-medium text-emerald-700">
                <CheckCircle2 className="h-4 w-4" />
                Learner Profile saved!
              </span>
            ) : (
              <span />
            )}
            <Button type="submit" disabled={saveMut.isPending}>
              {saveMut.isPending ? "Saving..." : "Save Profile Preferences"}
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}

export default function LearnerProfilePage() {
  const router = useRouter();
  const { user, loading } = useAuthStore();
  const { theme, setTheme } = useThemeStore();

  useEffect(() => {
    if (!loading && !user) router.replace("/login");
  }, [loading, user, router]);

  const { data: profile, isLoading } = useQuery({
    queryKey: ["learner-profile"],
    queryFn: getLearnerProfile,
    enabled: !!user,
  });

  if (loading || !user || isLoading || !profile) {
    return (
      <div className="flex min-h-screen items-center justify-center themed-canvas text-sm text-slate-500">
        Loading Learner Profile...
      </div>
    );
  }

  return (
    <AppShell
      title="Learner Profile & Preferences"
      subtitle="Personalize how the Adaptive Assistant explains concepts, plus choose your preferred IDE studio theme."
    >
      <div className="max-w-4xl mx-auto space-y-6">
        <ProfileEditorForm key={profile.id} initial={profile} />

        <Card className="border-indigo-100/80">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Palette className="h-4.5 w-4.5 text-violet-600" />
              Studio UI Theme
            </CardTitle>
          </CardHeader>
          <CardContent className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {THEMES.map((t) => {
              const selected = theme === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setTheme(t.id)}
                  className={`rounded-xl border p-3.5 text-left transition-all cursor-pointer ${
                    selected
                      ? "border-indigo-600 ring-2 ring-indigo-500/20 bg-indigo-50/40"
                      : "border-slate-200 bg-white hover:border-indigo-300"
                  }`}
                >
                  <div className="flex items-center justify-between mb-2">
                    <span
                      className="h-7 w-7 rounded-full border border-slate-300 shadow-2xs"
                      style={{
                        background: `linear-gradient(135deg, ${t.swatchBg} 50%, ${t.swatchAccent} 50%)`,
                      }}
                    />
                    {selected && <Badge variant="indigo">Active</Badge>}
                  </div>
                  <div className="text-xs font-bold text-slate-900">{t.label}</div>
                  <div className="text-[11px] text-slate-500 mt-0.5">{t.description}</div>
                </button>
              );
            })}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
