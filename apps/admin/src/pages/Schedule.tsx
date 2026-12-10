import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, cn } from "@workspace/ui";
import { useMemo, useState } from "react";
import { api } from "../api";
import { useBotName } from "../useBotName";
import { useAuth } from "../auth";
import { Empty, ErrorNote, Notice, PageHeader, Panel, Select, Table, TextInput } from "../components/ui";
import type { Clinic, Closure, Doctor, Schedule, Slot } from "../types";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function isoDay(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function mondayOf(d: Date): Date {
  const copy = new Date(d);
  copy.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  return copy;
}

function WeekGrid({ doctors }: { doctors: Doctor[] }) {
  const bot = useBotName();
  const [start, setStart] = useState(() => mondayOf(new Date()));
  const [doctorId, setDoctorId] = useState("");
  const [onlyOpen, setOnlyOpen] = useState(false);
  const slots = useQuery({
    queryKey: ["slots-week", isoDay(start), doctorId],
    queryFn: () => api.get<Slot[]>("/api/slots", { date: isoDay(start), days: 7, doctor_id: doctorId }),
  });
  const days = Array.from({ length: 7 }, (_, i) => {
    const d = new Date(start);
    d.setDate(start.getDate() + i);
    return isoDay(d);
  });
  const { times, cells } = useMemo(() => {
    const cells = new Map<string, { booked: number; capacity: number }>();
    const times = new Set<string>();
    for (const s of slots.data ?? []) {
      times.add(s.local_hhmm);
      const key = `${s.local_date} ${s.local_hhmm}`;
      const c = cells.get(key) ?? { booked: 0, capacity: 0 };
      c.booked += s.capacity - s.remaining;
      c.capacity += s.capacity;
      cells.set(key, c);
    }
    return { times: [...times].sort(), cells };
  }, [slots.data]);
  const totals = [...cells.values()].reduce((a, c) => ({ booked: a.booked + c.booked, capacity: a.capacity + c.capacity }), { booked: 0, capacity: 0 });
  const move = (days: number) => {
    const d = new Date(start);
    d.setDate(start.getDate() + days);
    setStart(d);
  };
  return (
    <Panel
      title={`Week of ${start.toLocaleDateString([], { day: "numeric", month: "long" })}`}
      actions={
        <div className="flex items-center gap-2">
          <Button variant="secondary" onClick={() => move(-7)} aria-label="Previous week">
            ‹
          </Button>
          <Button variant="secondary" onClick={() => setStart(mondayOf(new Date()))}>
            Today
          </Button>
          <Button variant="secondary" onClick={() => move(7)} aria-label="Next week">
            ›
          </Button>
        </div>
      }
    >
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div className="w-64">
          <Select label="Doctor" value={doctorId} onChange={(e) => setDoctorId(e.target.value)}>
            <option value="">All doctors</option>
            {doctors.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </Select>
        </div>
        <label className="flex min-h-11 items-center gap-2 text-sm">
          <input type="checkbox" checked={onlyOpen} onChange={(e) => setOnlyOpen(e.target.checked)} /> Show only open slots
        </label>
        <p className="ml-auto text-sm text-muted">
          Capacity used this week: <strong className="text-ink">{totals.capacity ? Math.round((totals.booked / totals.capacity) * 100) : 0}%</strong> ({totals.booked}/{totals.capacity})
        </p>
      </div>
      {times.length === 0 ? (
        <Empty>No slots this week. Add doctor schedules below, then generate slots.</Empty>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full border-separate border-spacing-1 text-center text-xs">
            <thead>
              <tr>
                <th scope="col" className="w-16" />
                {days.map((d, i) => (
                  <th key={d} scope="col" className="py-1 font-semibold text-muted">
                    {DAYS[i]} {Number(d.slice(8))}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {times.map((t) => (
                <tr key={t}>
                  <th scope="row" className="pr-2 text-right font-medium text-muted">
                    {t}
                  </th>
                  {days.map((d) => {
                    const c = cells.get(`${d} ${t}`);
                    if (!c || (onlyOpen && c.booked >= c.capacity)) return <td key={d} className="rounded-lg bg-canvas/60" />;
                    const left = c.capacity - c.booked;
                    const past = d < isoDay(new Date());
                    return (
                      <td
                        key={d}
                        className={cn(
                          "rounded-lg px-1 py-1.5",
                          past
                            ? "bg-canvas text-muted"
                            : left === 0
                              ? "bg-burgundy-700 text-white"
                              : left <= c.capacity / 3
                                ? "bg-burgundy-100 text-burgundy-900"
                                : "bg-emerald-50 text-emerald-700",
                        )}
                      >
                        <div className="font-semibold">
                          {c.booked}/{c.capacity}
                        </div>
                        <div>{past ? "Past" : left === 0 ? "Full" : `${left} left`}</div>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-2 text-xs text-muted">Each cell is booked / capacity at that start time. {bot} only offers open cells.</p>
        </div>
      )}
    </Panel>
  );
}

function ClinicHours({ clinic, editable }: { clinic: Clinic; editable: boolean }) {
  const qc = useQueryClient();
  const [hours, setHours] = useState(clinic.opening_hours);
  const save = useMutation({
    mutationFn: () => api.patch(`/api/clinics/${clinic.id}`, { opening_hours: hours }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["clinics"] }),
  });
  return (
    <div className="flex flex-col gap-2 rounded-xl border border-line p-4">
      <h3 className="text-sm font-semibold text-ink">{clinic.name}</h3>
      <div className="grid grid-cols-7 gap-2 text-xs">
        {DAYS.map((day, i) => {
          const h = hours[String(i)];
          return (
            <div key={day} className="flex flex-col gap-1">
              <span className="font-medium text-muted">{day}</span>
              {h ? (
                <>
                  <input aria-label={`${day} opens`} type="time" disabled={!editable} value={h[0]} onChange={(e) => setHours({ ...hours, [i]: [e.target.value, h[1]] })} className="rounded-lg border border-line px-1 py-1" />
                  <input aria-label={`${day} closes`} type="time" disabled={!editable} value={h[1]} onChange={(e) => setHours({ ...hours, [i]: [h[0], e.target.value] })} className="rounded-lg border border-line px-1 py-1" />
                </>
              ) : (
                <span className="py-1 text-muted">Closed</span>
              )}
              {editable && (
                <button type="button" className="text-left text-burgundy-800 underline" onClick={() => setHours({ ...hours, [i]: h ? null : ["08:00", "17:00"] })}>
                  {h ? "Close" : "Open"}
                </button>
              )}
            </div>
          );
        })}
      </div>
      {editable && (
        <div>
          <Button variant="secondary" onClick={() => save.mutate()} disabled={save.isPending}>
            Save hours
          </Button>
          {save.isSuccess && <span className="ml-2 text-xs text-emerald-700">Saved</span>}
        </div>
      )}
    </div>
  );
}

export function ScheduleView() {
  const { can } = useAuth();
  const editable = can("owner", "admin");
  const qc = useQueryClient();
  const clinics = useQuery({ queryKey: ["clinics"], queryFn: () => api.get<Clinic[]>("/api/clinics") });
  const doctors = useQuery({ queryKey: ["doctors"], queryFn: () => api.get<Doctor[]>("/api/doctors") });
  const schedules = useQuery({ queryKey: ["schedules"], queryFn: () => api.get<Schedule[]>("/api/schedules") });
  const closures = useQuery({ queryKey: ["closures"], queryFn: () => api.get<Closure[]>("/api/closures") });
  const refresh = () => ["schedules", "closures", "slots-week", "doctors", "clinics"].forEach((k) => qc.invalidateQueries({ queryKey: [k] }));

  const [rule, setRule] = useState({ doctor_id: "", weekday: "0", start_time: "08:00", end_time: "12:00", slot_minutes: "30", capacity_per_slot: "1" });
  const addRule = useMutation({
    mutationFn: () => api.post("/api/schedules", { ...rule, weekday: Number(rule.weekday), slot_minutes: Number(rule.slot_minutes), capacity_per_slot: Number(rule.capacity_per_slot) }),
    onSuccess: refresh,
  });
  const removeRule = useMutation({ mutationFn: (id: string) => api.del(`/api/schedules/${id}`), onSuccess: refresh });
  const [block, setBlock] = useState({ start_date: "", end_date: "", reason: "", doctor_id: "", clinic_id: "" });
  const addBlock = useMutation({
    mutationFn: () => api.post<{ slots_removed: number; booked_slots_kept: number }>("/api/closures", { ...block, end_date: block.end_date || block.start_date, doctor_id: block.doctor_id || null, clinic_id: block.clinic_id || null }),
    onSuccess: refresh,
  });
  const removeBlock = useMutation({ mutationFn: (id: string) => api.del(`/api/closures/${id}`), onSuccess: refresh });
  const generate = useMutation({ mutationFn: () => api.post<{ created: number }>("/api/slots/generate", { days: 28 }), onSuccess: refresh });
  const [clinic, setClinic] = useState({ name: "", address: "", timezone: "Asia/Singapore" });
  const addClinic = useMutation({
    mutationFn: () => api.post("/api/clinics", { ...clinic, address: clinic.address || null }),
    onSuccess: () => {
      setClinic({ name: "", address: "", timezone: clinic.timezone });
      refresh();
    },
  });
  const [doctor, setDoctor] = useState({ clinic_id: "", name: "", specialty: "", languages: "en" });
  const addDoctor = useMutation({
    mutationFn: () => api.post("/api/doctors", { ...doctor, languages: doctor.languages.split(",").map((l) => l.trim()).filter(Boolean) }),
    onSuccess: () => {
      setDoctor({ ...doctor, name: "", specialty: "" });
      refresh();
    },
  });

  const doctorName = (id: string | null) => doctors.data?.find((d) => d.id === id)?.name;
  const clinicName = (id: string | null) => clinics.data?.find((c) => c.id === id)?.name;

  return (
    <>
      <PageHeader
        title="Schedule"
        description="Slots and capacity by clinic and doctor, opening hours, and blocked dates."
        actions={
          editable && (
            <Button onClick={() => generate.mutate()} disabled={generate.isPending}>
              Generate slots (4 weeks)
            </Button>
          )
        }
      />
      {generate.isSuccess && <div className="mb-4"><Notice>{generate.data.created} new slots created.</Notice></div>}
      <div className="flex flex-col gap-6">
        <WeekGrid doctors={doctors.data ?? []} />

        <Panel title="Clinics and opening hours">
          <div className="flex flex-col gap-3">
            {clinics.data?.map((c) => <ClinicHours key={c.id} clinic={c} editable={editable} />)}
            {clinics.data?.length === 0 && <Empty>No clinics yet.</Empty>}
          </div>
          {editable && (
            <div className="mt-4 grid items-end gap-3 md:grid-cols-4">
              <TextInput label="Clinic name" value={clinic.name} onChange={(e) => setClinic({ ...clinic, name: e.target.value })} />
              <TextInput label="Address" value={clinic.address} onChange={(e) => setClinic({ ...clinic, address: e.target.value })} />
              <TextInput label="Time zone" value={clinic.timezone} onChange={(e) => setClinic({ ...clinic, timezone: e.target.value })} />
              <Button onClick={() => addClinic.mutate()} disabled={!clinic.name || addClinic.isPending}>
                Add clinic
              </Button>
              <div className="md:col-span-4">
                <ErrorNote error={addClinic.error} />
              </div>
            </div>
          )}
        </Panel>

        <Panel title="Doctor schedules" actions={<span className="text-xs text-muted">Changes apply to slots generated from now on.</span>}>
          <Table head={["Doctor", "Day", "Hours", "Slot length", "Patients per slot", ""]} empty={schedules.data?.length === 0 && <Empty>No weekly schedules yet.</Empty>}>
            {schedules.data?.map((s) => (
              <tr key={s.id}>
                <td className="font-medium">{doctorName(s.doctor_id)}</td>
                <td>{DAYS[s.weekday]}</td>
                <td>
                  {s.start_time.slice(0, 5)}–{s.end_time.slice(0, 5)}
                </td>
                <td>{s.slot_minutes} min</td>
                <td>{s.capacity_per_slot}</td>
                <td className="text-right">
                  {editable && (
                    <button type="button" className="text-sm text-danger underline" onClick={() => removeRule.mutate(s.id)}>
                      Remove
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </Table>
          {editable && (
            <div className="mt-4 grid items-end gap-3 md:grid-cols-7">
              <div className="md:col-span-2">
                <Select label="Doctor" value={rule.doctor_id} onChange={(e) => setRule({ ...rule, doctor_id: e.target.value })}>
                  <option value="">Choose</option>
                  {doctors.data?.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name}
                    </option>
                  ))}
                </Select>
              </div>
              <Select label="Day" value={rule.weekday} onChange={(e) => setRule({ ...rule, weekday: e.target.value })}>
                {DAYS.map((d, i) => (
                  <option key={d} value={i}>
                    {d}
                  </option>
                ))}
              </Select>
              <TextInput label="From" type="time" value={rule.start_time} onChange={(e) => setRule({ ...rule, start_time: e.target.value })} />
              <TextInput label="To" type="time" value={rule.end_time} onChange={(e) => setRule({ ...rule, end_time: e.target.value })} />
              <TextInput label="Slot (min)" type="number" min={5} value={rule.slot_minutes} onChange={(e) => setRule({ ...rule, slot_minutes: e.target.value })} />
              <TextInput label="Capacity" type="number" min={1} value={rule.capacity_per_slot} onChange={(e) => setRule({ ...rule, capacity_per_slot: e.target.value })} />
              <div className="md:col-span-7">
                <Button onClick={() => addRule.mutate()} disabled={!rule.doctor_id || addRule.isPending}>
                  Add weekly hours
                </Button>
                <ErrorNote error={addRule.error} />
              </div>
            </div>
          )}
        </Panel>

        <Panel title="Doctors">
          <ul className="flex flex-col gap-2 text-sm">
            {doctors.data?.map((d) => (
              <li key={d.id} className="flex justify-between border-b border-line pb-2">
                <span>
                  <strong>{d.name}</strong> · {d.specialty ?? "—"} · {clinicName(d.clinic_id)}
                </span>
                <span className="text-muted">{d.languages.join(", ").toUpperCase()}</span>
              </li>
            ))}
          </ul>
          {editable && (
            <div className="mt-4 grid items-end gap-3 md:grid-cols-5">
              <Select label="Clinic" value={doctor.clinic_id} onChange={(e) => setDoctor({ ...doctor, clinic_id: e.target.value })}>
                <option value="">Choose</option>
                {clinics.data?.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </Select>
              <TextInput label="Name" value={doctor.name} onChange={(e) => setDoctor({ ...doctor, name: e.target.value })} />
              <TextInput label="Specialty" value={doctor.specialty} onChange={(e) => setDoctor({ ...doctor, specialty: e.target.value })} />
              <TextInput label="Languages" hint="Codes, comma separated: en, zh, ms, ta, id" value={doctor.languages} onChange={(e) => setDoctor({ ...doctor, languages: e.target.value })} />
              <Button onClick={() => addDoctor.mutate()} disabled={!doctor.clinic_id || !doctor.name || addDoctor.isPending}>
                Add doctor
              </Button>
            </div>
          )}
        </Panel>

        <Panel title="Blocked dates, holidays and leave">
          <Table head={["Dates", "Applies to", "Reason", ""]} empty={closures.data?.length === 0 && <Empty>Nothing blocked.</Empty>}>
            {closures.data?.map((c) => (
              <tr key={c.id}>
                <td className="whitespace-nowrap">{c.start_date === c.end_date ? c.start_date : `${c.start_date} – ${c.end_date}`}</td>
                <td>{doctorName(c.doctor_id) ?? clinicName(c.clinic_id) ?? "All clinics"}</td>
                <td>{c.reason}</td>
                <td className="text-right">
                  {editable && (
                    <button type="button" className="text-sm text-danger underline" onClick={() => removeBlock.mutate(c.id)}>
                      Unblock
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </Table>
          {editable && (
            <div className="mt-4 grid items-end gap-3 md:grid-cols-6">
              <TextInput label="From" type="date" value={block.start_date} onChange={(e) => setBlock({ ...block, start_date: e.target.value })} />
              <TextInput label="To" type="date" value={block.end_date} onChange={(e) => setBlock({ ...block, end_date: e.target.value })} />
              <Select label="Doctor (leave)" value={block.doctor_id} onChange={(e) => setBlock({ ...block, doctor_id: e.target.value })}>
                <option value="">Any</option>
                {doctors.data?.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
              </Select>
              <Select label="Clinic" value={block.clinic_id} onChange={(e) => setBlock({ ...block, clinic_id: e.target.value })}>
                <option value="">All</option>
                {clinics.data?.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </Select>
              <TextInput label="Reason" value={block.reason} onChange={(e) => setBlock({ ...block, reason: e.target.value })} />
              <Button onClick={() => addBlock.mutate()} disabled={!block.start_date || !block.reason || addBlock.isPending}>
                Block dates
              </Button>
            </div>
          )}
          {addBlock.isSuccess && (
            <div className="mt-3">
              <Notice>
                Removed {addBlock.data.slots_removed} open slots.
                {addBlock.data.booked_slots_kept > 0 && ` ${addBlock.data.booked_slots_kept} slots already have bookings: reschedule them from Appointments.`}
              </Notice>
            </div>
          )}
          <ErrorNote error={addBlock.error} />
        </Panel>
      </div>
    </>
  );
}
