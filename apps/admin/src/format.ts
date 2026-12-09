export const STATUS_LABELS: Record<string, string> = {
  needs_person: "Needs a person",
  human: "Human",
  bot: "Bot",
  pending_customer: "Waiting on patient",
  "no-show": "No-show",
};

export function formatDate(iso: string | null | undefined, withTime = true): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return withTime
    ? d.toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })
    : d.toLocaleDateString([], { day: "numeric", month: "short", year: "numeric" });
}

export const LANGUAGE_LABELS: Record<string, string> = {
  en: "English",
  zh: "中文",
  ms: "Bahasa Melayu",
  ta: "தமிழ்",
  id: "Bahasa Indonesia",
};

export function initials(name: string | null | undefined): string {
  if (!name) return "V";
  return name
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() ?? "")
    .join("");
}

