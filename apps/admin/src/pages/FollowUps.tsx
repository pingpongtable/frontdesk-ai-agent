import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api";
import { useBotName } from "../useBotName";
import { Empty, PageHeader, StatusBadge, Table, Tabs } from "../components/ui";
import { formatDate } from "../format";
import type { FollowUp } from "../types";

const TYPE_LABELS: Record<string, string> = {
  prep_reminder: "Fasting / prep reminder",
  doc_checklist: "Document checklist",
  results_ready: "Results ready",
  post_visit: "Post-visit check-in",
  staff_task: "Staff task",
};

export function FollowUps() {
  const bot = useBotName();
  const [view, setView] = useState<"upcoming" | "staff" | "done">("upcoming");
  const items = useQuery({ queryKey: ["follow-ups"], queryFn: () => api.get<FollowUp[]>("/api/follow-ups") });
  const all = items.data ?? [];
  const shown = all.filter((f) =>
    view === "staff" ? f.type === "staff_task" && f.status === "scheduled" : view === "done" ? f.status !== "scheduled" : f.type !== "staff_task" && f.status === "scheduled",
  );
  return (
    <>
      <PageHeader
        title="Follow-ups"
        description={`Reminders ${bot} schedules before and after each visit, and tasks for the team. Messages are created when an appointment is booked.`}
      />
      <div className="mb-4">
        <Tabs
          label="Follow-ups"
          value={view}
          onChange={setView}
          items={[
            { value: "upcoming", label: "Next to send", count: all.filter((f) => f.type !== "staff_task" && f.status === "scheduled").length },
            { value: "staff", label: "Team tasks", count: all.filter((f) => f.type === "staff_task" && f.status === "scheduled").length },
            { value: "done", label: "Done", count: all.filter((f) => f.status !== "scheduled").length },
          ]}
        />
      </div>
      <Table head={["Follow-up", "Due", "Channel", "Note", "Status"]} empty={shown.length === 0 && <Empty>Nothing here.</Empty>}>
        {shown.map((f) => (
          <tr key={f.id}>
            <td className="font-medium">{TYPE_LABELS[f.type] ?? f.type}</td>
            <td className="whitespace-nowrap">{formatDate(f.due_at)}</td>
            <td className="capitalize">{f.channel}</td>
            <td className="max-w-md text-xs">{f.message ?? "Template message in the patient's language"}</td>
            <td>
              <StatusBadge status={f.status === "scheduled" ? "pending" : f.status === "done" ? "completed" : f.status} />
            </td>
          </tr>
        ))}
      </Table>
      <p className="mt-3 text-xs text-muted">Sending (email/SMS/chat) runs from the background worker, which isn&apos;t enabled in this build.</p>
    </>
  );
}
