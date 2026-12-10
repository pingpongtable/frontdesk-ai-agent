import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, cn } from "@workspace/ui";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api } from "../api";
import { useBotName } from "../useBotName";
import { useAuth } from "../auth";
import { Avatar, ErrorNote, StatusBadge, Tabs, Tag } from "../components/ui";
import { LANGUAGE_LABELS, formatDate } from "../format";
import type { ConversationDetail, ConversationItem, InboxView, Message } from "../types";

const VIEWS: { value: InboxView; label: string }[] = [
  { value: "all", label: "All" },
  { value: "bot", label: "Bot" },
  { value: "needs_person", label: "Needs a person" },
  { value: "human", label: "Human" },
  { value: "closed", label: "Closed" },
];

function ListItem({ c, active }: { c: ConversationItem; active: boolean }) {
  return (
    <li>
      <Link
        to={`/inbox/${c.id}`}
        aria-current={active ? "true" : undefined}
        className={cn("flex gap-3 rounded-xl px-3 py-3 hover:bg-surface", active && "bg-burgundy-50 ring-1 ring-burgundy-200")}
      >
        <Avatar name={c.end_user.name} />
        <span className="flex min-w-0 flex-1 flex-col gap-0.5">
          <span className="flex items-center justify-between gap-2">
            <span className="truncate text-sm font-semibold text-ink">{c.end_user.label}</span>
            <span className="flex-none text-xs text-muted">{formatDate(c.updated_at)}</span>
          </span>
          <span className="truncate text-sm text-muted">{c.last_message?.text ?? "No messages yet"}</span>
          <span className="flex flex-wrap gap-1.5">
            <StatusBadge status={c.view} />
            {c.ticket && <Tag>Ticket {c.ticket}</Tag>}
            {c.booked && <span className="text-xs font-medium text-emerald-700">Booked</span>}
          </span>
        </span>
      </Link>
    </li>
  );
}

function MessageView({ m, bot }: { m: Message; bot: string }) {
  if (m.role === "system") {
    return <li className="self-center rounded-full bg-canvas px-3 py-1 text-xs text-muted">{m.text} · {formatDate(m.created_at)}</li>;
  }
  const mine = m.role === "user";
  const staff = m.cards.find((c) => c.type === "staff") as { name?: string } | undefined;
  const who = mine ? "Patient" : m.role === "staff" ? (staff?.name ?? "Staff") : `${bot} (bot)`;
  return (
    <li className={cn("flex max-w-[78%] flex-col gap-1.5", mine ? "self-start" : "self-end items-end")}>
      <span className="text-xs font-medium text-muted">
        {who} · {formatDate(m.created_at)}
      </span>
      <div
        className={cn(
          "whitespace-pre-wrap rounded-2xl px-3.5 py-2.5 text-sm",
          mine ? "border border-line bg-white text-ink" : m.role === "staff" ? "bg-plum-100 text-ink" : "bg-primary text-white",
        )}
      >
        {m.text}
      </div>
      {m.sources.length > 0 && (
        <ul aria-label="Sources" className="flex flex-wrap justify-end gap-1.5">
          {m.sources.map((s) => (
            <li key={s.id} title={s.snippet} className="rounded-lg border border-line bg-white px-2 py-0.5 text-xs font-medium text-burgundy-800">
              {s.title}
            </li>
          ))}
        </ul>
      )}
      {m.role === "assistant" && m.model && (
        <span className="text-[11px] text-muted">
          {m.model}
          {m.latency_ms != null && ` · ${(m.latency_ms / 1000).toFixed(1)} s`}
          {m.prompt_tokens + m.completion_tokens > 0 && ` · ${m.prompt_tokens + m.completion_tokens} tokens`}
          {m.intent && ` · ${m.intent}`}
          {m.sources.length > 0 && " · grounded"}
        </span>
      )}
      {m.cards
        .filter((c) => c.type === "ticket" || c.type === "booked")
        .map((c, i) => (
          <span key={i} className="text-xs text-muted">
            {c.type === "ticket" ? `Opened ticket ${String(c.number)}` : `Booked ${String(c.reference)}`}
          </span>
        ))}
    </li>
  );
}

function Conversation({ id }: { id: string }) {
  const { me } = useAuth();
  const bot = useBotName();
  const qc = useQueryClient();
  const [draft, setDraft] = useState("");
  const detail = useQuery({
    queryKey: ["conversation", id],
    queryFn: () => api.get<ConversationDetail>(`/api/conversations/${id}`),
    refetchInterval: 4000,
  });
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["conversation", id] });
    void qc.invalidateQueries({ queryKey: ["conversations"] });
    void qc.invalidateQueries({ queryKey: ["inbox-counts"] });
  };
  const action = useMutation({
    mutationFn: (what: "takeover" | "release" | "close") => api.post(`/api/conversations/${id}/${what}`),
    onSuccess: refresh,
  });
  const reply = useMutation({
    mutationFn: (text: string) => api.post(`/api/conversations/${id}/messages`, { text }),
    onSuccess: () => {
      setDraft("");
      refresh();
    },
  });

  const c = detail.data;
  if (!c) return <p className="p-6 text-sm text-muted">{detail.isError ? "Couldn't load this chat." : "Loading…"}</p>;
  const mineToReply = c.view === "human" && c.assigned?.id === me?.id;
  const status =
    c.view === "bot" ? "Bot is handling this" : c.view === "closed" ? "Closed" : c.assigned ? `${c.assigned.id === me?.id ? "You are" : `${c.assigned.name} is`} replying` : "Waiting for a person";

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (draft.trim()) reply.mutate(draft.trim());
  }

  return (
    <section aria-label="Conversation" className="flex min-h-0 flex-1 flex-col">
      <header className="flex flex-wrap items-center gap-3 border-b border-line px-5 py-3.5">
        <Avatar name={c.end_user.name} />
        <div className="flex min-w-0 flex-1 flex-col">
          <h2 className="text-base font-semibold text-ink">{c.end_user.name ?? `Visitor ${c.end_user.id?.slice(0, 4).toUpperCase()}`}</h2>
          <span className="text-xs text-muted">
            {status}
            {c.end_user.locale && ` · ${LANGUAGE_LABELS[c.end_user.locale] ?? c.end_user.locale}`}
            {c.end_user.consented_at && ` · PDPA consent ${formatDate(c.end_user.consented_at)}`}
          </span>
        </div>
        {c.view !== "human" || c.assigned?.id !== me?.id ? (
          <Button onClick={() => action.mutate("takeover")} disabled={action.isPending}>
            Take over
          </Button>
        ) : (
          <Button variant="secondary" onClick={() => action.mutate("release")} disabled={action.isPending}>
            Hand back to bot
          </Button>
        )}
        {c.view !== "closed" && (
          <Button variant="secondary" onClick={() => action.mutate("close")} disabled={action.isPending}>
            Close chat
          </Button>
        )}
        {c.end_user.id && (
          <Link to={`/patients/${c.end_user.id}`} className="text-sm font-medium text-burgundy-800 underline">
            Patient profile
          </Link>
        )}
      </header>
      {c.tickets.length > 0 && (
        <div className="flex flex-wrap gap-2 border-b border-line bg-surface px-5 py-2 text-sm">
          {c.tickets.map((t) => (
            <Link key={t.id} to="/tickets" className="flex items-center gap-2 text-ink">
              <strong>{t.number}</strong> {t.subject} <StatusBadge status={t.priority} /> <StatusBadge status={t.status} />
            </Link>
          ))}
        </div>
      )}
      <ol aria-label="Messages" className="flex flex-1 flex-col gap-3 overflow-y-auto p-5">
        {c.messages.map((m) => (
          <MessageView key={m.id} m={m} bot={bot} />
        ))}
      </ol>
      <ErrorNote error={action.error ?? reply.error} />
      <form onSubmit={onSubmit} className="flex flex-col gap-2 border-t border-line bg-white p-4">
        {!mineToReply && c.view !== "closed" && (
          <p className="text-xs text-muted">{c.view === "bot" ? "The bot is replying. Take over to write to this patient yourself." : "Take over to reply."}</p>
        )}
        <div className="flex gap-2">
          <label htmlFor="reply" className="sr-only">
            Reply
          </label>
          <textarea
            id="reply"
            rows={2}
            value={draft}
            disabled={!mineToReply}
            onChange={(e) => setDraft(e.target.value)}
            placeholder={mineToReply ? "Write to the patient…" : ""}
            className="min-h-11 flex-1 rounded-xl border-[1.5px] border-line bg-surface px-3 py-2 text-sm focus:border-burgundy-500 focus:outline-none disabled:opacity-60"
          />
          <Button type="submit" disabled={!mineToReply || !draft.trim() || reply.isPending}>
            Send
          </Button>
        </div>
      </form>
    </section>
  );
}

export function Inbox() {
  const { conversationId } = useParams();
  const navigate = useNavigate();
  const [view, setView] = useState<InboxView>("all");
  const [q, setQ] = useState("");
  const list = useQuery({
    queryKey: ["conversations", view, q],
    queryFn: () => api.get<{ counts: Record<InboxView, number>; items: ConversationItem[] }>("/api/conversations", { view, q }),
    refetchInterval: 5000,
  });
  const items = list.data?.items ?? [];
  return (
    <div className="-mx-8 -my-7 flex h-screen">
      <aside aria-label="Conversations" className="flex w-[380px] flex-none flex-col border-r border-line bg-white">
        <div className="flex flex-col gap-3 border-b border-line p-4">
          <h1 className="font-display text-2xl font-semibold text-ink">Inbox</h1>
          <label htmlFor="inbox-search" className="sr-only">
            Search chats
          </label>
          <input
            id="inbox-search"
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search patients or messages"
            className="min-h-10 rounded-xl border-[1.5px] border-line bg-surface px-3 text-sm focus:border-burgundy-500 focus:outline-none"
          />
          <Tabs label="Filter chats" value={view} onChange={setView} items={VIEWS.map((v) => ({ ...v, count: list.data?.counts[v.value] }))} />
        </div>
        <ul className="flex flex-1 flex-col gap-1 overflow-y-auto p-2">
          {items.map((c) => (
            <ListItem key={c.id} c={c} active={c.id === conversationId} />
          ))}
          {list.isSuccess && items.length === 0 && <li className="p-6 text-center text-sm text-muted">No chats here yet.</li>}
        </ul>
      </aside>
      {conversationId ? (
        <Conversation id={conversationId} />
      ) : (
        <div className="flex flex-1 flex-col items-center justify-center gap-3 text-center text-sm text-muted">
          <p>Pick a chat to read it, see the sources behind each answer and take over.</p>
          {items[0] && (
            <Button variant="secondary" onClick={() => navigate(`/inbox/${items[0].id}`)}>
              Open the latest chat
            </Button>
          )}
        </div>
      )}
    </div>
  );
}
