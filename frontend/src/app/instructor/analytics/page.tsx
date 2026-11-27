"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, BarChart3 } from "lucide-react";
import { CourseBlueprint, getCourses } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { AppShell } from "@/components/layout/AppShell";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

export default function InstructorAnalyticsIndexPage() {
  const router = useRouter();
  const { user, loading } = useAuthStore();

  useEffect(() => {
    if (!loading && !user) router.replace("/login");
    if (!loading && user && user.role === "student") router.replace("/courses");
  }, [loading, user, router]);

  const { data: courses = [], isLoading } = useQuery<CourseBlueprint[]>({
    queryKey: ["courses"],
    queryFn: getCourses,
    enabled: !!user,
  });

  if (loading || !user) return null;

  return (
    <AppShell
      title="Instructor Analytics & Cohort Evidence"
      subtitle="Select a Course Blueprint to inspect Learning Objective coverage, BKT/ML insights, struggle clusters, and apply teacher overrides."
    >
      {isLoading ? (
        <p className="text-sm text-slate-500">Loading courses...</p>
      ) : courses.length === 0 ? (
        <Card>
          <CardContent className="p-8 text-center space-y-3">
            <BarChart3 className="h-9 w-9 text-indigo-400 mx-auto" />
            <p className="text-sm font-medium text-slate-800">No courses created yet.</p>
            <Link href="/instructor/course-design">
              <Button size="sm">Create Course Blueprint</Button>
            </Link>
          </CardContent>
        </Card>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {courses.map((c) => (
            <Card key={c.id} className="border-indigo-100/80">
              <CardHeader>
                <div className="flex items-center justify-between">
                  <Badge variant="indigo">{c.code}</Badge>
                  <Badge variant="outline">{c.knowledge_components.length} KCs</Badge>
                </div>
                <CardTitle className="mt-2">{c.title}</CardTitle>
              </CardHeader>
              <CardContent className="flex justify-end">
                <Link href={`/instructor/analytics/${c.id}`}>
                  <Button size="sm" className="gap-1.5">
                    Open Analytics Dashboard
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Button>
                </Link>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </AppShell>
  );
}
