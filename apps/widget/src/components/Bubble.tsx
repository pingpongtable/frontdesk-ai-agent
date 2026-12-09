import { cn } from "@workspace/ui";
import { useT } from "../I18nContext";
import type { ChatMessage } from "../types";
import { DocIcon } from "./icons";

function time(iso: string | null): string {
  if (!iso) return "";
  return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export function Bubble({ message, streaming = false }: { message: ChatMessage; streaming?: boolean }) {
  const t = useT();
  if (message.role === "system") {
    return (
      <li className="self-center rounded-full bg-canvas px-3 py-1 text-xs text-muted">{message.text}</li>
    );
  }
  const mine = message.role === "user";
  const staff = message.cards.find((c) => c.type === "staff") as { name?: string } | undefined;
  return (
    <li className={cn("flex max-w-[85%] flex-col gap-1.5", mine ? "items-end self-end" : "self-start")}>
      {staff?.name && (
        <span className="text-xs font-medium text-muted">
          {staff.name} · {t("supportTeam")}
        </span>
      )}
      <div
        className={cn(
          "whitespace-pre-wrap px-3.5 py-2.5 text-sm leading-normal",
          mine
            ? "rounded-[16px_16px_4px_16px] bg-primary text-primary-foreground"
            : "rounded-[16px_16px_16px_4px] border border-line bg-white text-ink",
        )}
      >
        {message.text}
        {streaming && (
          <span aria-hidden="true" className="ml-0.5 inline-block h-4 w-0.5 animate-pulse bg-primary align-[-3px]" />
        )}
      </div>
      {message.sources.length > 0 && (
        <ul aria-label={t("sources")} className="flex flex-wrap gap-1.5">
          {message.sources.map((s) => (
            <li key={s.id}>
              <span
                title={s.snippet}
                className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-white px-2.5 py-1 text-xs font-medium text-burgundy-800"
              >
                <DocIcon />
                {s.title}
              </span>
            </li>
          ))}
        </ul>
      )}
      {mine && message.created_at && <span className="text-[11px] text-muted">{time(message.created_at)}</span>}
    </li>
  );
}

export function Typing() {
  const t = useT();
  return (
    <li aria-label={t("typing")} className="flex gap-1 self-start rounded-2xl border border-line bg-white px-4 py-3">
      {[0, 150, 300].map((delay) => (
        <span
          key={delay}
          className="size-1.5 animate-bounce rounded-full bg-muted"
          style={{ animationDelay: `${delay}ms` }}
        />
      ))}
    </li>
  );
}
