"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2, GitBranch, GraduationCap, Link2, Plus, Sparkles, Trash2 } from "lucide-react";
import {
  BlueprintCreatePayload,
  CourseBlueprint,
  createCourseBlueprint,
  getCourses,
  getLabs,
  mapLabToKcs,
  proposeCourseBlueprint,
} from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { AppShell } from "@/components/layout/AppShell";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";

const INITIAL_BLUEPRINT: BlueprintCreatePayload = {
  code: "CS201",
  title: "Java Object-Oriented & PostgreSQL Engineering",
  description: "Adaptive course covering Java syntax, OOP encapsulation, SQL DDL/DML, and JDBC.",
  language: "java",
  policies: {
    allow_full_solutions: false,
    attempt_before_hint: 1,
    max_hints_per_lesson: 3,
    required_objective_codes: ["LO1", "LO2"],
    locked_kc_keys: [],
  },
  objectives: [
    {
      code: "LO1",
      title: "Design encapsulated multi-file OOP classes",
      description: "Constructors, access modifiers, and clean helper decomposition.",
      order_index: 0,
      is_required: true,
    },
    {
      code: "LO2",
      title: "Integrate relational PostgreSQL queries via JDBC",
      description: "Normalized schemas and parameterized PreparedStatement execution.",
      order_index: 1,
      is_required: true,
    },
  ],
  knowledge_components: [
    {
      kc_key: "java_syntax_types",
      name: "Java Types & Control Flow",
      description: "Variables, loops, methods, compiler error reading.",
      objective_code: "LO1",
      difficulty: 1,
      prerequisites: [],
      order_index: 0,
    },
    {
      kc_key: "java_oop_classes",
      name: "Classes, Constructors & Encapsulation",
      description: "Private fields, constructors, invariants.",
      objective_code: "LO1",
      difficulty: 2,
      prerequisites: ["java_syntax_types"],
      order_index: 1,
    },
    {
      kc_key: "sql_relational_crud",
      name: "PostgreSQL Tables & Queries",
      description: "CREATE TABLE, INSERT, SELECT, WHERE, ORDER BY.",
      objective_code: "LO2",
      difficulty: 3,
      prerequisites: ["java_syntax_types"],
      order_index: 2,
    },
    {
      kc_key: "java_jdbc_integration",
      name: "Java JDBC Parameterized Persistence",
      description: "PreparedStatement & ResultSet handling.",
      objective_code: "LO2",
      difficulty: 4,
      prerequisites: ["java_oop_classes", "sql_relational_crud"],
      order_index: 3,
    },
  ],
};

export default function CourseDesignPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { user, loading } = useAuthStore();

  const [prompt, setPrompt] = useState(
    "Design a Java + PostgreSQL practical OOP course teaching classes, constructors, SQL CRUD, and JDBC persistence."
  );
  const [blueprint, setBlueprint] = useState<BlueprintCreatePayload>(INITIAL_BLUEPRINT);
  const [providerUsed, setProviderUsed] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Virtual Lab linking state
  const [selectedCourseId, setSelectedCourseId] = useState("");
  const [selectedLabId, setSelectedLabId] = useState("");
  const [selectedKcIds, setSelectedKcIds] = useState<string[]>([]);
  const [mapSaved, setMapSaved] = useState(false);

  useEffect(() => {
    if (!loading && !user) router.replace("/login");
    if (!loading && user && user.role === "student") router.replace("/courses");
  }, [loading, user, router]);

  const { data: courses = [] } = useQuery<CourseBlueprint[]>({
    queryKey: ["courses"],
    queryFn: getCourses,
    enabled: !!user,
  });

  const { data: labs = [] } = useQuery({
    queryKey: ["labs"],
    queryFn: getLabs,
    enabled: !!user,
  });

  const proposeMut = useMutation({
    mutationFn: () =>
      proposeCourseBlueprint({
        description: prompt,
        language: blueprint.language,
        course_code: blueprint.code,
      }),
    onSuccess: (res) => {
      setBlueprint({
        ...INITIAL_BLUEPRINT,
        ...res.proposal,
        policies: res.proposal.policies || INITIAL_BLUEPRINT.policies,
      });
      setProviderUsed(res.provider_used);
      setErrorMsg(null);
    },
    onError: () => setErrorMsg("Failed to draft blueprint proposal."),
  });

  const createMut = useMutation({
    mutationFn: () => createCourseBlueprint(blueprint),
    onSuccess: async (created) => {
      await queryClient.invalidateQueries({ queryKey: ["courses"] });
      router.push(`/courses/${created.id}`);
    },
    onError: (err: unknown) => {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        "Validation or DAG cycle error creating blueprint.";
      setErrorMsg(msg);
    },
  });

  const mapMut = useMutation({
    mutationFn: () => mapLabToKcs(selectedLabId, selectedKcIds),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["courses"] });
      setMapSaved(true);
      setTimeout(() => setMapSaved(false), 3000);
    },
  });

  if (loading || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center themed-canvas text-sm text-slate-500">
        Loading Course Designer...
      </div>
    );
  }

  const effectiveCourse = courses.find((c) => c.id === (selectedCourseId || courses[0]?.id));
  const effectiveLabId = selectedLabId || labs[0]?.id || "";

  return (
    <AppShell
      title="Adaptive Course Design Studio"
      subtitle="Dedicated pedagogy designer — completely separate from Docker lab infrastructure setup. Define Objectives, Prerequisite DAGs, and Tutor Policies."
    >
      <div className="space-y-6">
        {/* AI Curriculum Proposal Card */}
        <Card className="border-indigo-200 bg-gradient-to-r from-indigo-50/50 via-white to-violet-50/40">
          <CardHeader>
            <CardTitle className="flex items-center justify-between">
              <span className="flex items-center gap-2">
                <Sparkles className="h-4.5 w-4.5 text-violet-600" />
                Step 1: AI-Assisted Curriculum Blueprint Draft (Optional)
              </span>
              {providerUsed && <Badge variant="violet">Drafted by {providerUsed}</Badge>}
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <Textarea
              rows={2}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder="Describe the syllabus, topics, and practical DB/coding skills students need to learn..."
            />
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs text-slate-600">
                <span>Primary Language:</span>
                <select
                  value={blueprint.language}
                  onChange={(e) =>
                    setBlueprint({
                      ...blueprint,
                      language: e.target.value as BlueprintCreatePayload["language"],
                    })
                  }
                  className="h-8 rounded-md border border-slate-300 bg-white px-2 text-xs"
                >
                  <option value="java">Java 21</option>
                  <option value="python">Python 3</option>
                  <option value="cpp">C++</option>
                  <option value="javascript">JavaScript</option>
                  <option value="sql">PostgreSQL SQL</option>
                </select>
              </div>
              <Button
                type="button"
                variant="ai"
                size="sm"
                onClick={() => proposeMut.mutate()}
                disabled={proposeMut.isPending}
                className="gap-1.5"
              >
                <Sparkles className="h-3.5 w-3.5" />
                {proposeMut.isPending ? "Generating Proposal..." : "Generate Blueprint Proposal"}
              </Button>
            </div>
          </CardContent>
        </Card>

        {/* Manual Blueprint Editor + DAG Reviewer */}
        <Card className="border-indigo-100/80">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <GraduationCap className="h-4.5 w-4.5 text-indigo-600" />
              Step 2: Review &amp; Customize Course Blueprint, Prerequisite DAG &amp; Guardrails
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-6">
            {errorMsg && (
              <div className="flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">
                <AlertCircle className="h-4 w-4 shrink-0" />
                {errorMsg}
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div className="space-y-1">
                <Label>Course Code</Label>
                <Input
                  value={blueprint.code}
                  onChange={(e) => setBlueprint({ ...blueprint, code: e.target.value })}
                />
              </div>
              <div className="sm:col-span-2 space-y-1">
                <Label>Course Title</Label>
                <Input
                  value={blueprint.title}
                  onChange={(e) => setBlueprint({ ...blueprint, title: e.target.value })}
                />
              </div>
            </div>

            <div className="space-y-1">
              <Label>Course Description</Label>
              <Textarea
                rows={2}
                value={blueprint.description}
                onChange={(e) => setBlueprint({ ...blueprint, description: e.target.value })}
              />
            </div>

            {/* Pedagogical Policies */}
            <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 space-y-3">
              <div className="text-xs font-bold uppercase tracking-wider text-slate-700">
                Pedagogical &amp; Assistant Guardrails
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
                <label className="flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={blueprint.policies.allow_full_solutions}
                    onChange={(e) =>
                      setBlueprint({
                        ...blueprint,
                        policies: {
                          ...blueprint.policies,
                          allow_full_solutions: e.target.checked,
                        },
                      })
                    }
                  />
                  <span>Allow tutor to show full solutions</span>
                </label>
                <div className="flex items-center gap-2">
                  <Label className="text-xs whitespace-nowrap">Attempt Before Hint:</Label>
                  <Input
                    type="number"
                    min={0}
                    max={5}
                    value={blueprint.policies.attempt_before_hint}
                    onChange={(e) =>
                      setBlueprint({
                        ...blueprint,
                        policies: {
                          ...blueprint.policies,
                          attempt_before_hint: Number(e.target.value) || 0,
                        },
                      })
                    }
                    className="h-8 w-20"
                  />
                </div>
                <div className="flex items-center gap-2">
                  <Label className="text-xs whitespace-nowrap">Max Hints / Lesson:</Label>
                  <Input
                    type="number"
                    min={1}
                    max={20}
                    value={blueprint.policies.max_hints_per_lesson}
                    onChange={(e) =>
                      setBlueprint({
                        ...blueprint,
                        policies: {
                          ...blueprint.policies,
                          max_hints_per_lesson: Number(e.target.value) || 3,
                        },
                      })
                    }
                    className="h-8 w-20"
                  />
                </div>
              </div>
            </div>

            {/* Knowledge Components & Prerequisite Graph */}
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
                  <GitBranch className="h-4 w-4 text-indigo-600" />
                  Knowledge Components &amp; Prerequisite Edges
                </div>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() =>
                    setBlueprint({
                      ...blueprint,
                      knowledge_components: [
                        ...blueprint.knowledge_components,
                        {
                          kc_key: `kc_${blueprint.knowledge_components.length + 1}`,
                          name: "New Knowledge Component",
                          description: "",
                          objective_code: blueprint.objectives[0]?.code || "LO1",
                          difficulty: 2,
                          prerequisites: [],
                          order_index: blueprint.knowledge_components.length,
                        },
                      ],
                    })
                  }
                  className="h-7 text-xs gap-1"
                >
                  <Plus className="h-3.5 w-3.5" /> Add KC Node
                </Button>
              </div>

              <div className="space-y-2.5">
                {blueprint.knowledge_components.map((kc, idx) => (
                  <div
                    key={idx}
                    className="grid grid-cols-1 md:grid-cols-12 gap-2 items-center rounded-lg border border-slate-200 bg-white p-3 text-xs"
                  >
                    <div className="md:col-span-3">
                      <Label className="text-[10px]">KC Key (unique slug)</Label>
                      <Input
                        value={kc.kc_key}
                        onChange={(e) => {
                          const next = [...blueprint.knowledge_components];
                          next[idx] = { ...kc, kc_key: e.target.value };
                          setBlueprint({ ...blueprint, knowledge_components: next });
                        }}
                        className="h-8 font-mono text-xs"
                      />
                    </div>
                    <div className="md:col-span-4">
                      <Label className="text-[10px]">Title</Label>
                      <Input
                        value={kc.name}
                        onChange={(e) => {
                          const next = [...blueprint.knowledge_components];
                          next[idx] = { ...kc, name: e.target.value };
                          setBlueprint({ ...blueprint, knowledge_components: next });
                        }}
                        className="h-8 text-xs"
                      />
                    </div>
                    <div className="md:col-span-4">
                      <Label className="text-[10px]">Prerequisite keys (comma-sep)</Label>
                      <Input
                        value={kc.prerequisites.join(", ")}
                        onChange={(e) => {
                          const next = [...blueprint.knowledge_components];
                          next[idx] = {
                            ...kc,
                            prerequisites: e.target.value
                              .split(",")
                              .map((s) => s.trim())
                              .filter(Boolean),
                          };
                          setBlueprint({ ...blueprint, knowledge_components: next });
                        }}
                        className="h-8 font-mono text-xs"
                        placeholder="e.g. java_syntax_types"
                      />
                    </div>
                    <div className="md:col-span-1 flex justify-end pt-3">
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => {
                          const next = blueprint.knowledge_components.filter((_, i) => i !== idx);
                          setBlueprint({ ...blueprint, knowledge_components: next });
                        }}
                        disabled={blueprint.knowledge_components.length <= 1}
                        className="h-8 w-8 p-0 text-rose-600"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="flex justify-end">
              <Button
                type="button"
                size="lg"
                onClick={() => createMut.mutate()}
                disabled={createMut.isPending}
                className="gap-2"
              >
                <CheckCircle2 className="h-4 w-4" />
                {createMut.isPending ? "Validating DAG & Saving..." : "Validate DAG & Create Course Blueprint"}
              </Button>
            </div>
          </CardContent>
        </Card>

        {/* Link Existing Virtual Coding Lab -> Course Knowledge Components */}
        {courses.length > 0 && labs.length > 0 && (
          <Card className="border-cyan-200/80">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Link2 className="h-4 w-4 text-cyan-600" />
                Bridge Virtual Coding Labs to Course KCs
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4 text-xs">
              <p className="text-slate-600">
                Link a provisioned Docker Virtual Lab to Knowledge Components so every student code/SQL run automatically updates BKT mastery and emits xAPI telemetry.
              </p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="space-y-1">
                  <Label>Select Course</Label>
                  <select
                    value={effectiveCourse?.id || ""}
                    onChange={(e) => {
                      setSelectedCourseId(e.target.value);
                      setSelectedKcIds([]);
                    }}
                    className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-3 text-xs"
                  >
                    {courses.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.code}: {c.title}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="space-y-1">
                  <Label>Select Provisioned Virtual Lab</Label>
                  <select
                    value={effectiveLabId}
                    onChange={(e) => setSelectedLabId(e.target.value)}
                    className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-3 text-xs"
                  >
                    {labs.map((l) => (
                      <option key={l.id} value={l.id}>
                        {l.course_code}: {l.course_name} ({l.template_id})
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {effectiveCourse && (
                <div className="flex flex-wrap gap-2">
                  {effectiveCourse.knowledge_components.map((kc) => {
                    const checked = selectedKcIds.includes(kc.id);
                    return (
                      <button
                        key={kc.id}
                        type="button"
                        onClick={() =>
                          setSelectedKcIds((prev) =>
                            checked ? prev.filter((x) => x !== kc.id) : [...prev, kc.id]
                          )
                        }
                        className={`rounded-full px-3 py-1 text-xs border cursor-pointer transition-colors ${
                          checked
                            ? "bg-cyan-600 text-white border-cyan-600"
                            : "bg-white text-slate-700 border-slate-200 hover:border-cyan-400"
                        }`}
                      >
                        {kc.name} ({kc.kc_key})
                      </button>
                    );
                  })}
                </div>
              )}

              <div className="flex items-center justify-between">
                {mapSaved ? (
                  <span className="text-emerald-700 font-medium">Lab → KC bridge saved!</span>
                ) : (
                  <span />
                )}
                <Button
                  type="button"
                  variant="teal"
                  size="sm"
                  onClick={() => mapMut.mutate()}
                  disabled={mapMut.isPending || !effectiveLabId || selectedKcIds.length === 0}
                >
                  Save Lab-to-KC Mapping
                </Button>
              </div>
            </CardContent>
          </Card>
        )}
      </div>
    </AppShell>
  );
}
