import type { ReactNode } from "react";
import { cn } from "./cn";

type Tone = "tag" | "success" | "danger" | "neutral";

const tones: Record<Tone, string> = {
  tag: "bg-tag text-tag-foreground",
  success: "bg-emerald-50 text-emerald-700",
  danger: "bg-danger-soft text-danger",
  neutral: "bg-gray-100 text-gray-700",
};

export function Badge({ tone = "tag", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span className={cn("inline-flex rounded-full px-2 py-0.5 text-xs font-medium", tones[tone])}>
      {children}
    </span>
  );
}
