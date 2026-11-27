import * as React from "react";
import { cn } from "@/lib/utils";

export function Badge({
  className,
  variant = "default",
  ...props
}: React.HTMLAttributes<HTMLSpanElement> & {
  variant?:
    | "default"
    | "success"
    | "warning"
    | "destructive"
    | "outline"
    | "indigo"
    | "teal"
    | "violet";
}) {
  const styles = {
    default: "bg-indigo-600 text-white shadow-2xs",
    success: "bg-emerald-50 text-emerald-700 border border-emerald-200",
    warning: "bg-amber-50 text-amber-800 border border-amber-200",
    destructive: "bg-rose-50 text-rose-700 border border-rose-200",
    outline: "border border-slate-200 text-slate-700 bg-white",
    indigo: "bg-indigo-50 text-indigo-700 border border-indigo-200",
    teal: "bg-cyan-50 text-cyan-800 border border-cyan-200",
    violet: "bg-violet-50 text-violet-700 border border-violet-200",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium",
        styles[variant],
        className
      )}
      {...props}
    />
  );
}
