import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@workspace/ui";
import { useState } from "react";
import { Link } from "react-router";
import { api } from "../api";
import { useBotName } from "../useBotName";
import { Empty, ErrorNote, PageHeader, Panel, Select, Stat, StatusBadge, Table, Tabs, TextInput } from "../components/ui";
import { LANGUAGE_LABELS } from "../format";
import type { AppointmentRow, Customer, Package, Slot } from "../types";

const STATUSES = ["pending", "confirmed", "rescheduled", "completed", "no-show", "cancelled"] as const;
type Filter = "" | (typeof STATUSES)[number];

function SlotPicker({ doctorId, value, onChange, label = "Time" }: { doctorId?: string; value: string; onChange: (id: string) => void; label?: string }) {
  const [day, setDay] = useState(() => new Date().toISOString().slice(0, 10));
  const slots = useQuery({
    queryKey: ["slots", day, doctorId],
    queryFn: () => api.get<Slot[]>("/api/slots", { date: day, days: 1, doctor_id: doctorId, available_only: true }),
  });
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <TextInput label="Date" type="date" value={day} onChange={(e) => setDay(e.target.value)} />
      <Select label={label} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">{slots.data?.length ? "Choose a time" : "No open times that day"}</option>
        {slots.data?.map((s) => (
          <option key={s.id} value={s.id}>
            {s.local_hhmm} · {s.doctor} · {s.remaining} left
          </option>
        ))}
      </Select>
    </div>
  );
}

function NewAppointment({ onDone }: { onDone: () => void }) {
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [userId, setUserId] = useState("");
  const [packageId, setPackageId] = useState("");
  const [slotId, setSlotId] = useState("");
  const users = useQuery({ queryKey: ["end-users", q], queryFn: () => api.get<{ items: Customer[] }>("/api/end-users", { q, limit: 20 }) });
  const packages = useQuery({ queryKey: ["packages"], queryFn: () => api.get<Package[]>("/api/packages") });
  const create = useMutation({
    mutationFn: () => api.post("/api/appointments", { end_user_id: userId, slot_id: slotId, package_id: packageId || null }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["appointments"] });
      onDone();
    },
  });
  return (
    <Panel title="New appointment">
      <div className="grid gap-4 md:grid-cols-2">
        <TextInput label="Find patient" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name, email or phone" />
        <Select label="Patient" value={userId} onChange={(e) => setUserId(e.target.value)}>
          <option value="">Choose a patient</option>
          {users.data?.items.map((u) => (
            <option key={u.id} value={u.id}>
              {u.name ?? "Visitor"} {u.phone ? `· ${u.phone}` : ""}
            </option>
          ))}
        </Select>
        <Select label="Package" value={packageId} onChange={(e) => setPackageId(e.target.value)}>
          <option value="">No package</option>
          {packages.data?.filter((p) => p.is_active).map((p) => (
            <option key={p.id} value={p.id}>
              {p.name} · {p.currency} {p.price}
            </option>
          ))}
        </Select>
        <div className="md:col-span-2">
          <SlotPicker value={slotId} onChange={setSlotId} />
        </div>
      </div>
      <div className="mt-4 flex gap-2">
        <Button onClick={() => create.mutate()} disabled={!userId || !slotId || create.isPending}>
          Book appointment
        </Button>
        <Button variant="secondary" onClick={onDone}>
          Cancel
        </Button>
      </div>
      <div className="mt-3">
        <ErrorNote error={create.error} />
      </div>
    </Panel>
  );
}

function ageOf(dob: string): number {
  const d = new Date(`${dob}T00:00:00`);
  const now = new Date();
  return now.getFullYear() - d.getFullYear() - (now < new Date(now.getFullYear(), d.getMonth(), d.getDate()) ? 1 : 0);
}

function Detail({ row, onClose }: { row: AppointmentRow; onClose: () => void }) {
  const bot = useBotName();
  const qc = useQueryClient();
  const [newSlot, setNewSlot] = useState("");
  const done = () => {
    void qc.invalidateQueries({ queryKey: ["appointments"] });
    void qc.invalidateQueries({ queryKey: ["appointment-summary"] });
  };
  const setStatus = useMutation({ mutationFn: (status: string) => api.patch(`/api/appointments/${row.id}`, { status }), onSuccess: done });
  const reschedule = useMutation({
    mutationFn: () => api.post(`/api/appointments/${row.id}/reschedule`, { slot_id: newSlot }),
    onSuccess: () => {
      setNewSlot("");
      done();
    },
  });
  const live = ["pending", "confirmed", "rescheduled"].includes(row.status);
  return (
    <Panel title={`${row.reference} · ${row.customer.name}`} actions={<Button variant="secondary" onClick={onClose}>Close</Button>}>
      <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
        {[
          ["Package", row.package?.name ?? "—"],
          ["When", `${row.local_date} · ${row.local_time}`],
          ["Doctor", `${row.doctor.name} · ${row.clinic}`],
          ["Add-ons", row.add_ons.join(", ") || "—"],
          ["Total", row.total],
          ["Booked via", row.source === "chat" ? `Chat with ${bot}` : `Staff${row.created_by ? ` (${row.created_by})` : ""}`],
          ["Contact", [row.customer.phone, row.customer.email].filter(Boolean).join(" · ") || "—"],
          ["Language", row.customer.locale ? (LANGUAGE_LABELS[row.customer.locale] ?? row.customer.locale) : "—"],
        ].map(([k, v]) => (
          <div key={k} className="flex justify-between gap-3 border-b border-line py-1.5">
            <dt className="text-muted">{k}</dt>
            <dd className="text-right font-medium text-ink">{v}</dd>
          </div>
        ))}
      </dl>
      {row.patient && (
        <div className="mt-4">
          <h3 className="mb-2 text-sm font-semibold text-ink">Patient details at booking</h3>
          <dl className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
            {[
              ["Name", row.patient.full_name],
              ["Date of birth", row.patient.date_of_birth ? `${row.patient.date_of_birth} (age ${ageOf(row.patient.date_of_birth)})` : null],
              ["Gender", row.patient.gender],
              ["Phone", row.patient.phone],
              ["Email", row.patient.email],
              ["Nationality", row.patient.nationality],
              ["Passport", row.patient.passport_number],
            ]
              .filter(([, v]) => v)
              .map(([k, v]) => (
                <div key={k} className="flex justify-between gap-3 border-b border-line py-1">
                  <dt className="text-muted">{k}</dt>
                  <dd className="text-right font-medium text-ink">{v}</dd>
                </div>
              ))}
          </dl>
        </div>
      )}
      {row.conversation_id && (
        <Link to={`/inbox/${row.conversation_id}`} className="mt-3 inline-block text-sm font-medium text-burgundy-800 underline">
          Open the chat it came from
        </Link>
      )}
      <div className="mt-4 flex flex-wrap gap-2">
        {live && <Button onClick={() => setStatus.mutate("confirmed")}>Confirm</Button>}
        <Button variant="secondary" onClick={() => setStatus.mutate("completed")}>
          Mark completed
        </Button>
        <Button variant="secondary" onClick={() => setStatus.mutate("no-show")}>
          Mark no-show
        </Button>
        {row.status !== "cancelled" && (
          <Button variant="danger" onClick={() => setStatus.mutate("cancelled")}>
            Cancel appointment
          </Button>
        )}
      </div>
      {live && (
        <div className="mt-5 flex flex-col gap-3 border-t border-line pt-4">
          <h3 className="text-sm font-semibold text-ink">Reschedule</h3>
          <SlotPicker doctorId={row.doctor.id} value={newSlot} onChange={setNewSlot} label="New time" />
          <div>
            <Button onClick={() => reschedule.mutate()} disabled={!newSlot || reschedule.isPending}>
              Move appointment
            </Button>
          </div>
        </div>
      )}
      <div className="mt-3">
        <ErrorNote error={setStatus.error ?? reschedule.error} />
      </div>
    </Panel>
  );
}

export function Appointments() {
  const bot = useBotName();
  const [status, setStatus] = useState<Filter>("");
  const [q, setQ] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [creating, setCreating] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const summary = useQuery({ queryKey: ["appointment-summary"], queryFn: () => api.get<Record<string, number>>("/api/appointments/summary") });
  const rows = useQuery({
    queryKey: ["appointments", status, q, from, to],
    queryFn: () => api.get<AppointmentRow[]>("/api/appointments", { status_filter: status, q, date_from: from, date_to: to }),
  });
  const s = summary.data;
  const current = rows.data?.find((r) => r.id === selected);
  return (
    <>
      <PageHeader
        title="Appointments"
        description={`Every screening appointment, booked by ${bot} or your team.`}
        actions={<Button onClick={() => setCreating(true)}>New appointment</Button>}
      />
      <div className="mb-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Today" value={s?.today ?? "—"} />
        <Stat label="Upcoming" value={s?.upcoming ?? "—"} hint={`${s?.pending ?? 0} waiting to confirm`} />
        <Stat label="Booked in chat" value={s?.from_chat ?? "—"} />
        <Stat label="No-shows" value={s?.no_show ?? "—"} hint={`${s?.completed ?? 0} completed`} />
      </div>
      {creating && (
        <div className="mb-6">
          <NewAppointment onDone={() => setCreating(false)} />
        </div>
      )}
      {current && (
        <div className="mb-6">
          <Detail row={current} onClose={() => setSelected(null)} />
        </div>
      )}
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <Tabs
          label="Status"
          value={status}
          onChange={setStatus}
          items={[{ value: "" as Filter, label: "All" }, ...STATUSES.map((v) => ({ value: v as Filter, label: v === "no-show" ? "No-show" : v[0].toUpperCase() + v.slice(1) }))]}
        />
        <div className="ml-auto grid grid-cols-3 gap-2">
          <TextInput label="Search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Patient or PH-…" />
          <TextInput label="From" type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
          <TextInput label="To" type="date" value={to} onChange={(e) => setTo(e.target.value)} />
        </div>
      </div>
      <Table head={["Booking", "Patient", "Package", "Date", "Doctor", "Total", "Source", "Status"]} empty={rows.data?.length === 0 && <Empty>No appointments match.</Empty>}>
        {rows.data?.map((r) => (
          <tr key={r.id} className="cursor-pointer hover:bg-surface" onClick={() => setSelected(r.id)}>
            <td className="whitespace-nowrap">
              <button type="button" className="font-medium text-burgundy-800 underline" onClick={() => setSelected(r.id)}>
                {r.reference}
              </button>
            </td>
            <td>
              <div className="font-medium text-ink">{r.customer.name}</div>
              <div className="text-xs text-muted">{[r.customer.country, r.customer.locale && LANGUAGE_LABELS[r.customer.locale]].filter(Boolean).join(" · ")}</div>
            </td>
            <td>
              {r.package?.name ?? "—"}
              {r.add_ons.length > 0 && <div className="text-xs text-muted">+ {r.add_ons.join(", ")}</div>}
            </td>
            <td className="whitespace-nowrap">
              {r.local_date}
              <div className="text-xs text-muted">{r.local_time}</div>
            </td>
            <td>{r.doctor.name}</td>
            <td className="whitespace-nowrap">{r.total}</td>
            <td>{r.source === "chat" ? "Chat" : "Staff"}</td>
            <td>
              <StatusBadge status={r.status} />
            </td>
          </tr>
        ))}
      </Table>
    </>
  );
}
