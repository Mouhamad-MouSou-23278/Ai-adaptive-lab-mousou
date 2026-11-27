"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, BookOpen, CheckCircle2, Compass, GraduationCap, Plus } from "lucide-react";
import { CourseBlueprint, getCourses, joinCourse } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { AppShell } from "@/components/layout/AppShell";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

export default function CoursesListPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { user, loading } = useAuthStore();

  useEffect(() => {
    if (!loading && !user) router.replace("/login");
  }, [loading, user, router]);

  const { data: courses = [], isLoading } = useQuery<CourseBlueprint[]>({
    queryKey: ["courses"],
    queryFn: getCourses,
    enabled: !!user,
  });

  const joinMut = useMutation({
    mutationFn: (courseId: string) => joinCourse(courseId),
    onSuccess: async (_, courseId) => {
      await queryClient.invalidateQueries({ queryKey: ["course-state", courseId] });
      router.push(`/courses/${courseId}`);
    },
  });

  if (loading || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center themed-canvas text-sm text-slate-500">
        Loading Adaptive Courses...
      </div>
    );
  }

  const isInstructor = user.role === "instructor" || user.role === "admin";

  return (
    <AppShell
      title="Adaptive Courses & Knowledge Blueprints"
      subtitle="Master concepts step-by-step via diagnostic calibration, BKT tracking, approved lessons, and isolated labs."
    >
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-xs text-slate-600">
            <Compass className="h-4 w-4 text-indigo-600" />
            <span>Each course decomposes skills into a verified Knowledge Component DAG.</span>
          </div>
          {isInstructor && (
            <Link href="/instructor/course-design">
              <Button size="sm" className="gap-1.5">
                <Plus className="h-4 w-4" />
                Design Course Blueprint
              </Button>
            </Link>
          )}
        </div>

        {isLoading ? (
          <p className="text-sm text-slate-500">Loading courses...</p>
        ) : courses.length === 0 ? (
          <Card className="border-dashed border-indigo-200">
            <CardContent className="p-10 text-center space-y-3">
              <GraduationCap className="mx-auto h-10 w-10 text-indigo-400" />
              <p className="text-sm font-semibold text-slate-800">No Adaptive Courses created yet.</p>
              <p className="text-xs text-slate-500">
                {isInstructor
                  ? "Use Course Design to draft an AI-assisted or manual Course Blueprint."
                  : "Ask your instructor to publish a Course Blueprint."}
              </p>
              {isInstructor && (
                <Link href="/instructor/course-design">
                  <Button size="sm">Create First Course Blueprint</Button>
                </Link>
              )}
            </CardContent>
          </Card>
        ) : (
          <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
            {courses.map((course) => (
              <Card key={course.id} className="border-indigo-100/80 hover:shadow-md transition-shadow">
                <CardHeader className="pb-3">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <Badge variant="indigo" className="mb-2">
                        {course.code} · {course.language.toUpperCase()}
                      </Badge>
                      <CardTitle>{course.title}</CardTitle>
                    </div>
                    <Badge variant="success">{course.status}</Badge>
                  </div>
                </CardHeader>
                <CardContent className="space-y-4">
                  <p className="text-xs text-slate-600 line-clamp-2">
                    {course.description || "Structured coding + database mastery track."}
                  </p>

                  <div className="flex flex-wrap gap-2 text-[11px] text-slate-600">
                    <span className="rounded-md bg-slate-50 border border-slate-200 px-2 py-1">
                      {course.objectives.length} Learning Objectives
                    </span>
                    <span className="rounded-md bg-slate-50 border border-slate-200 px-2 py-1">
                      {course.knowledge_components.length} Knowledge Components
                    </span>
                    <span className="rounded-md bg-slate-50 border border-slate-200 px-2 py-1">
                      {course.linked_labs.length} Linked Virtual Labs
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-100">
                    {isInstructor ? (
                      <div className="flex gap-2">
                        <Link href={`/courses/${course.id}`}>
                          <Button size="sm" variant="outline" className="gap-1.5">
                            <BookOpen className="h-3.5 w-3.5" />
                            Manage Lessons &amp; Overview
                          </Button>
                        </Link>
                        <Link href={`/instructor/analytics/${course.id}`}>
                          <Button size="sm" className="gap-1.5">
                            Analytics
                            <ArrowRight className="h-3.5 w-3.5" />
                          </Button>
                        </Link>
                      </div>
                    ) : (
                      <div className="flex gap-2 w-full justify-end">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => joinMut.mutate(course.id)}
                          disabled={joinMut.isPending}
                          className="gap-1.5"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                          {joinMut.isPending ? "Initializing..." : "Open Adaptive Path"}
                        </Button>
                        <Link href={`/courses/${course.id}/diagnostic`}>
                          <Button size="sm" className="gap-1.5">
                            Start Diagnostic
                            <ArrowRight className="h-3.5 w-3.5" />
                          </Button>
                        </Link>
                      </div>
                    )}
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
