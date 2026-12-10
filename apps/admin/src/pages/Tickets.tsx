import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@workspace/ui";
import { useState } from "react";
import { Link } from "react-router";
import { api } from "../api";
import { useBotName } from "../useBotName";
import { Empty, ErrorNote, PageHeader, Panel, Select, StatusBadge, Table, Tabs, TextArea } from "../components/ui";
import { formatDate } from "../format";
import type { Account, Ticket } from "../types";

type View = "open" | "mine" | "resolved" | "all";

function TicketPanel({ t, staff, onClose }: { t: Ticket; staff: Account[]; onClose: () => void }) {
  const qc = useQueryClient();
  const [resolution, setResolution] = useState(t.resolution ?? "");
  const update = useMutation({
    mutationFn: (body: Partial<Ticket>) => api.patch(`/api/tickets/${t.id}`, body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["tickets"] }),
  });
  return (
    <Panel title={`${t.reference} · ${t.subject}`} actions={<Button variant="secondary" onClick={onClose}>Close</Button>}>
      <p className="mb-4 text-sm text-ink">{t.summary ?? "No summary."}</p>
      {t.conversation_id && (
        <Link to={`/inbox/${t.conversation_id}`} className="mb-4 inline-block text-sm font-medium text-burgundy-800 underline">
          Reply to patient in the chat
        </Link>
      )}
      <div className="grid gap-4 md:grid-cols-3">
        <Select label="Status" value={t.status} onChange={(e) => update.mutate({ status: e.target.value as Ticket["status"] })}>
          <option value="open">Open</option>
          <option value="pending_customer">Waiting on patient</option>
          <option value="resolved">Resolved</option>
          <option value="closed">Closed</option>
        </Select>
        <Select label="Priority" value={t.priority} onChange={(e) => update.mutate({ priority: e.target.value as Ticket["priority"] })}>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </Select>
        <Select label="Assigned to" value={t.assignee_id ?? ""} onChange={(e) => update.mutate({ assignee_id: e.target.value || null })}>
          <option value="">Nobody</option>
          {staff.map((a) => (
            <option key={a.id} value={a.id}>
              {a.full_name}
            </option>
          ))}
        </Select>
        <div className="md:col-span-3">
          <TextArea label="Resolution" value={resolution} onChange={(e) => setResolution(e.target.value)} />
        </div>
      </div>
      <div className="mt-3 flex gap-2">
        <Button onClick={() => update.mutate({ resolution, status: "resolved" })} disabled={update.isPending}>
          Resolve
        </Button>
        <Button variant="secondary" onClick={() => update.mutate({ resolution })} disabled={update.isPending}>
          Save note
        </Button>
      </div>
      <ErrorNote error={update.error} />
    </Panel>
  );
}

export function Tickets() {
  const bot = useBotName();
  const [view, setView] = useState<View>("open");
  const [selected, setSelected] = useState<string | null>(null);
  const tickets = useQuery({ queryKey: ["tickets"], queryFn: () => api.get<Ticket[]>("/api/tickets") });
  const me = useQuery({ queryKey: ["me-id"], queryFn: () => api.get<{ id: string }>("/api/auth/me") });
  const staff = useQuery({ queryKey: ["accounts"], queryFn: () => api.get<Account[]>("/api/accounts"), retry: false });
  const all = tickets.data ?? [];
  const done = (t: Ticket) => t.status === "resolved" || t.status === "closed";
  const shown = all.filter((t) => (view === "open" ? !done(t) : view === "resolved" ? done(t) : view === "mine" ? t.assignee_id === me.data?.id : true));
  const current = all.find((t) => t.id === selected);
  return (
    <>
      <PageHeader title="Tickets" description={`Complaints ${bot} escalated, and issues your team opened.`} />
      {current && (
        <div className="mb-6">
          <TicketPanel t={current} staff={staff.data ?? []} onClose={() => setSelected(null)} />
        </div>
      )}
      <div className="mb-4">
        <Tabs
          label="Tickets"
          value={view}
          onChange={setView}
          items={[
            { value: "open", label: "Open", count: all.filter((t) => !done(t)).length },
            { value: "mine", label: "Mine", count: all.filter((t) => t.assignee_id === me.data?.id).length },
            { value: "resolved", label: "Resolved", count: all.filter(done).length },
            { value: "all", label: "All", count: all.length },
          ]}
        />
      </div>
      <Table head={["Ticket", "Issue", "Patient", "Priority", "Status", "Assigned", "Opened"]} empty={shown.length === 0 && <Empty>No tickets here.</Empty>}>
        {shown.map((t) => (
          <tr key={t.id} className="cursor-pointer hover:bg-surface" onClick={() => setSelected(t.id)}>
            <td>
              <button type="button" className="font-medium text-burgundy-800 underline">
                {t.reference}
              </button>
            </td>
            <td>
              {t.subject}
              <div className="text-xs capitalize text-muted">{t.category}</div>
            </td>
            <td>{t.customer ?? "—"}</td>
            <td>
              <StatusBadge status={t.priority} />
            </td>
            <td>
              <StatusBadge status={t.status} />
            </td>
            <td>{t.assignee ?? "—"}</td>
            <td className="whitespace-nowrap">{formatDate(t.created_at)}</td>
          </tr>
        ))}
      </Table>
    </>
  );
}
