import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@workspace/ui";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api } from "../api";
import { useBotName } from "../useBotName";
import { useAuth } from "../auth";
import { Avatar, Empty, ErrorNote, Notice, PageHeader, Panel, Select, StatusBadge, Table, Tag, TextArea, TextInput } from "../components/ui";
import { LANGUAGE_LABELS, formatDate } from "../format";
import type { AppointmentRow, Customer } from "../types";

export function Patients() {
  const bot = useBotName();
  const [q, setQ] = useState("");
  const [language, setLanguage] = useState("");
  const [tag, setTag] = useState("");
  const [hasBooking, setHasBooking] = useState("");
  const users = useQuery({
    queryKey: ["end-users", q, language, tag, hasBooking],
    queryFn: () => api.get<{ total: number; items: Customer[] }>("/api/end-users", { q, language, tag, has_booking: hasBooking, limit: 200 }),
  });
  return (
    <>
      <PageHeader title="Patients" description={`Everyone who has chatted with ${bot} or booked. Patients are created the first time they chat, after PDPA consent.`} />
      <div className="mb-4 grid gap-3 md:grid-cols-4">
        <TextInput label="Search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name, email or phone" />
        <Select label="Language" value={language} onChange={(e) => setLanguage(e.target.value)}>
          <option value="">All languages</option>
          {Object.entries(LANGUAGE_LABELS).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </Select>
        <TextInput label="Tag" value={tag} onChange={(e) => setTag(e.target.value)} placeholder="e.g. International" />
        <Select label="Bookings" value={hasBooking} onChange={(e) => setHasBooking(e.target.value)}>
          <option value="">Everyone</option>
          <option value="true">Has a booking</option>
          <option value="false">No bookings</option>
        </Select>
      </div>
      <Table head={["Patient", "Country", "Language", "Tags", "Bookings", "Last active"]} empty={users.data?.items.length === 0 && <Empty>No patients match.</Empty>}>
        {users.data?.items.map((u) => (
          <tr key={u.id}>
            <td>
              <Link to={`/patients/${u.id}`} className="flex items-center gap-3">
                <Avatar name={u.name} />
                <span>
                  <span className="block font-medium text-burgundy-800 underline">{u.name ?? `Visitor ${u.id.slice(0, 4).toUpperCase()}`}</span>
                  <span className="text-xs text-muted">{u.email ?? u.phone ?? "Anonymous"}</span>
                </span>
              </Link>
            </td>
            <td>{u.country ?? "—"}</td>
            <td>{u.locale ? (LANGUAGE_LABELS[u.locale] ?? u.locale) : "—"}</td>
            <td>
              <span className="flex flex-wrap gap-1">
                {u.tags.map((t) => (
                  <Tag key={t}>{t}</Tag>
                ))}
                {u.open_ticket && <StatusBadge status="open" />}
              </span>
            </td>
            <td>{u.upcoming ? `${u.upcoming} upcoming` : (u.bookings ?? 0)}</td>
            <td className="whitespace-nowrap">{formatDate(u.last_seen_at)}</td>
          </tr>
        ))}
      </Table>
      {users.data && <p className="mt-2 text-xs text-muted">{users.data.total} patients</p>}
    </>
  );
}

interface Detail {
  user: Customer;
  conversations: { id: string; status: string; messages: number; first_message: string | null; updated_at: string }[];
  appointments: AppointmentRow[];
  tickets: { id: string; number: string; subject: string; status: string; priority: string }[];
}

export function PatientDetail() {
  const bot = useBotName();
  const { userId } = useParams();
  const navigate = useNavigate();
  const { can } = useAuth();
  const qc = useQueryClient();
  const detail = useQuery({ queryKey: ["end-user", userId], queryFn: () => api.get<Detail>(`/api/end-users/${userId}`) });
  const [form, setForm] = useState({ name: "", email: "", phone: "", country: "", locale: "", tags: "", notes: "" });
  useEffect(() => {
    const u = detail.data?.user;
    if (u) setForm({ name: u.name ?? "", email: u.email ?? "", phone: u.phone ?? "", country: u.country ?? "", locale: u.locale ?? "", tags: u.tags.join(", "), notes: u.notes ?? "" });
  }, [detail.data]);
  const save = useMutation({
    mutationFn: () =>
      api.patch(`/api/end-users/${userId}`, {
        ...Object.fromEntries(Object.entries(form).map(([k, v]) => [k, v || null])),
        tags: form.tags.split(",").map((t) => t.trim()).filter(Boolean),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["end-user", userId] }),
  });
  const erase = useMutation({
    mutationFn: () => api.del(`/api/end-users/${userId}`),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["end-users"] });
      navigate("/patients");
    },
  });
  const d = detail.data;
  if (!d) return <p className="text-sm text-muted">{detail.isError ? "Patient not found." : "Loading…"}</p>;
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });
  return (
    <>
      <PageHeader
        title={d.user.name ?? "Visitor"}
        description={d.user.consented_at ? `PDPA consent given ${formatDate(d.user.consented_at)}` : "No PDPA consent recorded"}
        actions={
          d.conversations[0] && (
            <Button variant="secondary" onClick={() => navigate(`/inbox/${d.conversations[0].id}`)}>
              Open latest chat
            </Button>
          )
        }
      />
      <div className="grid gap-6 xl:grid-cols-[1fr_1.4fr]">
        <Panel title="Details">
          <div className="flex flex-col gap-3">
            <TextInput label="Name" value={form.name} onChange={set("name")} />
            <TextInput label="Email" type="email" value={form.email} onChange={set("email")} />
            <TextInput label="Phone" value={form.phone} onChange={set("phone")} />
            <TextInput label="Country" value={form.country} onChange={set("country")} />
            <Select label="Preferred language" value={form.locale} onChange={set("locale")}>
              <option value="">Not set</option>
              {Object.entries(LANGUAGE_LABELS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </Select>
            <TextInput label="Tags" hint="Comma separated, e.g. International, Corporate plan" value={form.tags} onChange={set("tags")} />
            <div className="rounded-xl bg-surface p-3 text-sm">
              <div className="mb-1 font-medium text-ink">Booking details</div>
              <dl className="grid grid-cols-2 gap-x-4 gap-y-1">
                <dt className="text-muted">Date of birth</dt>
                <dd>{d.user.date_of_birth ?? "—"}</dd>
                <dt className="text-muted">Gender</dt>
                <dd className="capitalize">{d.user.gender ?? "—"}</dd>
                <dt className="text-muted">Nationality</dt>
                <dd>{d.user.nationality ?? "—"}</dd>
                <dt className="text-muted">Passport</dt>
                <dd>{d.user.passport_number ?? "—"}</dd>
              </dl>
              <p className="mt-1 text-xs text-muted">
                {d.user.details_consented_at ? `Patient agreed to store these on ${formatDate(d.user.details_consented_at)}.` : "Not provided by the patient yet."} ID numbers are always masked.
              </p>
            </div>
            <TextArea label="Notes for the team" value={form.notes} onChange={set("notes")} />
            <div>
              <Button onClick={() => save.mutate()} disabled={save.isPending}>
                Save changes
              </Button>
            </div>
            {save.isSuccess && <Notice>Saved.</Notice>}
            <ErrorNote error={save.error ?? erase.error} />
            {can("owner", "admin") && (
              <div className="mt-4 border-t border-line pt-4">
                <Button
                  variant="danger"
                  onClick={() => {
                    if (window.confirm("Delete this patient's chats and contact details? This can't be undone.")) erase.mutate();
                  }}
                >
                  Delete patient data
                </Button>
                <p className="mt-2 text-xs text-muted">Removes chats and contact details, as PDPA requires on request. Appointment records stay, anonymised.</p>
              </div>
            )}
          </div>
        </Panel>
        <div className="flex flex-col gap-6">
          <Panel title="Appointments">
            <Table head={["Booking", "Package", "Date", "Status", "Via"]} empty={d.appointments.length === 0 && <Empty>No appointments.</Empty>}>
              {d.appointments.map((a) => (
                <tr key={a.id}>
                  <td className="font-medium">{a.reference}</td>
                  <td>{a.package?.name ?? "—"}</td>
                  <td className="whitespace-nowrap">
                    {a.local_date} {a.local_time}
                  </td>
                  <td>
                    <StatusBadge status={a.status} />
                  </td>
                  <td>{a.source === "chat" ? bot : (a.created_by ?? "Staff")}</td>
                </tr>
              ))}
            </Table>
          </Panel>
          <Panel title="Conversations">
            <ul className="flex flex-col gap-2">
              {d.conversations.map((c) => (
                <li key={c.id}>
                  <Link to={`/inbox/${c.id}`} className="flex items-center justify-between gap-3 rounded-xl border border-line px-3 py-2 hover:bg-surface">
                    <span className="min-w-0">
                      <span className="block truncate text-sm font-medium text-ink">{c.first_message ?? "(no messages)"}</span>
                      <span className="text-xs text-muted">
                        {c.messages} messages · {formatDate(c.updated_at)}
                      </span>
                    </span>
                    <StatusBadge status={c.status === "open" ? "bot" : c.status === "handed_off" ? "human" : "closed"} />
                  </Link>
                </li>
              ))}
              {d.conversations.length === 0 && <Empty>No chats.</Empty>}
            </ul>
          </Panel>
          {d.tickets.length > 0 && (
            <Panel title="Tickets">
              <ul className="flex flex-col gap-2 text-sm">
                {d.tickets.map((t) => (
                  <li key={t.id} className="flex items-center gap-2">
                    <strong>{t.number}</strong> {t.subject} <StatusBadge status={t.priority} /> <StatusBadge status={t.status} />
                  </li>
                ))}
              </ul>
            </Panel>
          )}
        </div>
      </div>
    </>
  );
}
