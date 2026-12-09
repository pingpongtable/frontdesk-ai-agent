import { cn } from "./cn";

export function OnlineDot({ online }: { online: boolean }) {
  return (
    <span
      aria-label={online ? "online" : "offline"}
      className={cn("inline-block size-2 rounded-full", online ? "bg-online" : "bg-gray-400")}
    />
  );
}
