import { useQuery } from "@tanstack/react-query";
import { cn } from "@workspace/ui";
import { useState } from "react";
import { Link } from "react-router";
import { api } from "../api";
import { Empty, PageHeader, Panel, Stat, Table, Tabs } from "../components/ui";

interface Day {
  date: string;
  primary: number;
  fallback: number;
  other: number;
  cost: number;
}

interface Summary {
  month: { tokens: number; cost: string; conversations: number; avg_tokens_per_conversation: number; avg_reply_seconds: number | null };
  budget: { monthly_tokens: number | null; used: number; percent: number | null; alert_percent: number; alert: boolean; exhausted: boolean };
  by_day: Day[];
  by_model: { model: string; role: string; tokens_in: number; tokens_out: number; calls: number; cost: string; share: number }[];
  top_conversations: { conversation_id: string; tokens: number; cost: string }[];
}

// Validated with the dataviz palette checker (light surface): passes lightness, chroma, CVD
// and normal-vision separation; the lighter series is below 3:1 contrast, so the chart ships
// with a legend and a table view.
const SERIES = [
  { key: "primary" as const, label: "Primary model", color: "#a8304f" },
  { key: "fallback" as const, label: "Fallback models", color: "#bf83bd" },
];

const fmt = new Intl.NumberFormat();
const compact = new Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 1 });
const ROLE_LABELS: Record<string, string> = { primary: "Primary", fallback: "Fallback", decisions: "Decisions (triage, grounding)", embeddings: "Embeddings", other: "Other" };

function DailyChart({ days }: { days: Day[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const [table, setTable] = useState(false);
  const max = Math.max(1, ...days.map((d) => d.primary + d.fallback));
  const shown = hover !== null ? days[hover] : null;
  const label = (d: string) => new Date(`${d}T00:00:00`).toLocaleDateString([], { day: "numeric", month: "short" });
  return (
    <Panel
      title="Reply tokens by day"
      actions={
        <button type="button" className="text-sm font-medium text-burgundy-800 underline" onClick={() => setTable(!table)}>
          {table ? "Show chart" : "Show table"}
        </button>
      }
    >
      <ul aria-label="Legend" className="mb-3 flex gap-4 text-xs text-ink">
        {SERIES.map((s) => (
          <li key={s.key} className="flex items-center gap-1.5">
            <span aria-hidden="true" className="size-2.5 rounded-sm" style={{ background: s.color }} />
            {s.label}
          </li>
        ))}
      </ul>
      {table ? (
        <Table head={["Date", "Primary", "Fallback", "Decisions & embeddings", "Cost (USD)"]}>
          {days.map((d) => (
            <tr key={d.date}>
              <td>{d.date}</td>
              <td>{fmt.format(d.primary)}</td>
              <td>{fmt.format(d.fallback)}</td>
              <td>{fmt.format(d.other)}</td>
              <td>{d.cost.toFixed(4)}</td>
            </tr>
          ))}
        </Table>
      ) : (
        <div className="relative">
          <div className="flex h-48 items-end gap-[2px] border-b border-line" role="img" aria-label="Daily reply tokens, primary and fallback models. Use Show table for the numbers." onMouseLeave={() => setHover(null)}>
            {days.map((d, i) => (
              <div key={d.date} className="flex h-full min-w-0 flex-1 flex-col justify-end" onMouseEnter={() => setHover(i)}>
                <div
                  className={cn("rounded-t-[4px]", hover === i && "opacity-90")}
                  style={{ height: `${(d.fallback / max) * 100}%`, background: SERIES[1].color, marginBottom: d.fallback && d.primary ? 2 : 0 }}
                />
                <div className={cn(!d.fallback && "rounded-t-[4px]")} style={{ height: `${(d.primary / max) * 100}%`, background: SERIES[0].color }} />
              </div>
            ))}
          </div>
          <div className="mt-1 flex justify-between text-[11px] text-muted">
            <span>{days[0] && label(days[0].date)}</span>
            <span>{days.at(-1) && label(days.at(-1)!.date)}</span>
          </div>
          <span className="absolute -top-1 left-0 text-[11px] text-muted">{compact.format(max)}</span>
          {shown && (
            <div role="status" className="pointer-events-none absolute right-0 top-0 rounded-xl border border-line bg-white px-3 py-2 text-xs shadow-sm">
              <div className="font-semibold text-ink">{label(shown.date)}</div>
              <div>Primary: {fmt.format(shown.primary)}</div>
              <div>Fallback: {fmt.format(shown.fallback)}</div>
              <div className="text-muted">Cost ${shown.cost.toFixed(4)}</div>
            </div>
          )}
        </div>
      )}
      <p className="mt-2 text-xs text-muted">Decision (Jev) and embedding tokens are in the table and the model breakdown below.</p>
    </Panel>
  );
}

export function Usage() {
  const [days, setDays] = useState<"7" | "30" | "90">("30");
  const data = useQuery({ queryKey: ["usage", days], queryFn: () => api.get<Summary>("/api/usage/summary", { days }) });
  const s = data.data;
  const pct = s?.budget.percent ?? 0;
  return (
    <>
      <PageHeader title="Usage" description="Tokens, cost and speed across every model." actions={<Tabs label="Period" value={days} onChange={setDays} items={[{ value: "7", label: "7 days" }, { value: "30", label: "30 days" }, { value: "90", label: "90 days" }]} />} />
      {s?.budget.alert && (
        <p role="alert" className={cn("mb-4 rounded-xl px-4 py-3 text-sm", s.budget.exhausted ? "bg-danger-soft text-danger" : "bg-amber-50 text-amber-800")}>
          {s.budget.exhausted
            ? "The monthly token budget is used up: replies now come from the fallback models."
            : `${pct}% of this month's token budget is used (alert at ${s.budget.alert_percent}%).`}{" "}
          <Link to="/models" className="font-medium underline">
            Change budget or models
          </Link>
        </p>
      )}
      <div className="mb-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Tokens this month" value={s ? compact.format(s.month.tokens) : "—"} />
        <Stat label="Cost this month" value={s ? `$${Number(s.month.cost).toFixed(2)}` : "—"} hint="OpenRouter, all models" />
        <Stat label="Conversations" value={s?.month.conversations ?? "—"} hint={s ? `avg ${fmt.format(s.month.avg_tokens_per_conversation)} tokens each` : undefined} />
        <Stat label="Reply time" value={s?.month.avg_reply_seconds != null ? `${s.month.avg_reply_seconds} s` : "—"} hint="average, until the reply is ready" />
      </div>
      <div className="grid gap-6 xl:grid-cols-[2fr_1fr]">
        {s && s.by_day.some((d) => d.primary + d.fallback > 0) ? <DailyChart days={s.by_day} /> : <Panel title="Reply tokens by day"><Empty>No usage yet in this period.</Empty></Panel>}
        <Panel title="Monthly budget">
          {s?.budget.monthly_tokens ? (
            <div className="flex flex-col gap-3">
              <div className="font-display text-2xl font-semibold text-ink">{pct}%</div>
              <div
                role="meter"
                aria-label="Monthly token budget used"
                aria-valuenow={Math.min(pct, 100)}
                aria-valuemin={0}
                aria-valuemax={100}
                className="h-3 overflow-hidden rounded-full bg-canvas"
              >
                <div className={cn("h-full rounded-full", pct >= 100 ? "bg-danger" : pct >= s.budget.alert_percent ? "bg-amber-500" : "bg-primary")} style={{ width: `${Math.min(pct, 100)}%` }} />
              </div>
              <p className="text-sm text-muted">
                {fmt.format(s.budget.used)} of {fmt.format(s.budget.monthly_tokens)} tokens · alert at {s.budget.alert_percent}% · resets on the 1st. At 100% replies switch to your fallback model.
              </p>
            </div>
          ) : (
            <Empty>No monthly budget set.</Empty>
          )}
        </Panel>
      </div>
      <h2 className="mb-3 mt-8 text-lg font-semibold text-ink">By model</h2>
      <Table head={["Model", "Role", "Calls", "Tokens in", "Tokens out", "Cost (USD)", "Share"]} empty={s?.by_model.length === 0 && <Empty>No model calls yet.</Empty>}>
        {s?.by_model.map((m) => (
          <tr key={`${m.model}-${m.role}`}>
            <td className="font-medium">{m.model}</td>
            <td>{ROLE_LABELS[m.role] ?? m.role}</td>
            <td>{fmt.format(m.calls)}</td>
            <td>{fmt.format(m.tokens_in)}</td>
            <td>{m.tokens_out ? fmt.format(m.tokens_out) : "—"}</td>
            <td>{Number(m.cost).toFixed(4)}</td>
            <td>{(m.share * 100).toFixed(1)}%</td>
          </tr>
        ))}
      </Table>
      <h2 className="mb-3 mt-8 text-lg font-semibold text-ink">Costliest conversations</h2>
      <Table head={["Conversation", "Tokens", "Cost (USD)"]} empty={s?.top_conversations.length === 0 && <Empty>None yet.</Empty>}>
        {s?.top_conversations.map((c) => (
          <tr key={c.conversation_id}>
            <td>
              <Link to={`/inbox/${c.conversation_id}`} className="font-medium text-burgundy-800 underline">
                Open chat
              </Link>
            </td>
            <td>{fmt.format(c.tokens)}</td>
            <td>{Number(c.cost).toFixed(4)}</td>
          </tr>
        ))}
      </Table>
    </>
  );
}
