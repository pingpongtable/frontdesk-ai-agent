import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@workspace/ui";
import { useState } from "react";
import { api } from "../api";
import { useBotName } from "../useBotName";
import { Empty, ErrorNote, PageHeader, Panel, Select, StatusBadge, Table, TextArea, TextInput, Toggle } from "../components/ui";
import type { AddOn, Package } from "../types";

type Draft = Omit<Package, "id" | "duration_minutes" | "min_age" | "max_age"> & {
  id?: string;
  duration_minutes: string;
  min_age: string;
  max_age: string;
};

const blank: Draft = {
  code: "",
  name: "",
  description: "",
  preparation: "",
  eligibility: "",
  category: "Health screening",
  price: "",
  currency: "SGD",
  duration_minutes: "",
  min_age: "",
  max_age: "",
  gender: null,
  is_active: true,
};

const num = (v: string) => (v.trim() ? Number(v) : null);

function PackageForm({ initial, onDone }: { initial: Draft; onDone: () => void }) {
  const bot = useBotName();
  const qc = useQueryClient();
  const [d, setD] = useState(initial);
  const set = (k: keyof Draft, v: string | boolean) => setD({ ...d, [k]: v });
  const save = useMutation({
    mutationFn: () => {
      const body = { ...d, duration_minutes: num(d.duration_minutes), min_age: num(d.min_age), max_age: num(d.max_age), code: d.code || null };
      delete (body as { id?: string }).id;
      return d.id ? api.patch(`/api/packages/${d.id}`, body) : api.post("/api/packages", body);
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["packages"] });
      onDone();
    },
  });
  return (
    <Panel title={d.id ? `Edit ${initial.name}` : "New package"}>
      <div className="grid gap-4 md:grid-cols-2">
        <TextInput label="Package name" value={d.name} onChange={(e) => set("name", e.target.value)} required />
        <TextInput label="Code" value={d.code ?? ""} onChange={(e) => set("code", e.target.value)} />
        <TextInput label="Price (S$)" inputMode="decimal" value={d.price} onChange={(e) => set("price", e.target.value)} required />
        <TextInput label="Duration (minutes)" type="number" value={d.duration_minutes} onChange={(e) => set("duration_minutes", e.target.value)} />
        <Select label="Category" value={d.category} onChange={(e) => set("category", e.target.value)}>
          {["Health screening", "Pre-employment", "Women's health", "Senior", "Consultation"].map((c) => (
            <option key={c}>{c}</option>
          ))}
        </Select>
        <TextInput label="Who it's for (shown to patients)" value={d.eligibility ?? ""} onChange={(e) => set("eligibility", e.target.value)} />
        <div className="grid grid-cols-3 gap-3 md:col-span-2">
          <TextInput label="Minimum age" type="number" min={0} value={d.min_age} onChange={(e) => set("min_age", e.target.value)} hint="Checked when booking." />
          <TextInput label="Maximum age" type="number" min={0} value={d.max_age} onChange={(e) => set("max_age", e.target.value)} />
          <Select label="Only for" value={d.gender ?? ""} onChange={(e) => setD({ ...d, gender: (e.target.value || null) as Draft["gender"] })}>
            <option value="">Anyone</option>
            <option value="female">Women</option>
            <option value="male">Men</option>
          </Select>
        </div>
        <div className="md:col-span-2">
          <TextArea label="Short description (shown in chat)" value={d.description ?? ""} onChange={(e) => set("description", e.target.value)} />
        </div>
        <div className="md:col-span-2">
          <TextArea label="Preparation" hint="Sent with the booking confirmation and the fasting reminder." value={d.preparation ?? ""} onChange={(e) => set("preparation", e.target.value)} />
        </div>
        <Toggle label="Active" hint={`Patients can book it and ${bot} offers it.`} checked={d.is_active} onChange={(v) => set("is_active", v)} />
      </div>
      <div className="mt-4 flex gap-2">
        <Button onClick={() => save.mutate()} disabled={!d.name || !d.price || save.isPending}>
          Save package
        </Button>
        <Button variant="secondary" onClick={onDone}>
          Discard
        </Button>
      </div>
      <div className="mt-3">
        <ErrorNote error={save.error} />
      </div>
    </Panel>
  );
}

function AddOnForm({ packages, onDone }: { packages: Package[]; onDone: () => void }) {
  const qc = useQueryClient();
  const [d, setD] = useState({ name: "", description: "", price: "", package_id: "", suggest_reason: "", min_age: "", gender: "" });
  const save = useMutation({
    mutationFn: () =>
      api.post("/api/add-ons", {
        ...d,
        package_id: d.package_id || null,
        min_age: d.min_age ? Number(d.min_age) : null,
        gender: d.gender || null,
        suggest_reason: d.suggest_reason || null,
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["add-ons"] });
      onDone();
    },
  });
  return (
    <Panel title="New add-on">
      <div className="grid gap-4 md:grid-cols-4">
        <TextInput label="Name" value={d.name} onChange={(e) => setD({ ...d, name: e.target.value })} />
        <TextInput label="Price (S$)" value={d.price} onChange={(e) => setD({ ...d, price: e.target.value })} />
        <Select label="Applies to" value={d.package_id} onChange={(e) => setD({ ...d, package_id: e.target.value })}>
          <option value="">All packages</option>
          {packages.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </Select>
        <TextInput label="Description" value={d.description} onChange={(e) => setD({ ...d, description: e.target.value })} />
        <div className="md:col-span-2">
          <TextInput label="Why suggest it (shown in chat)" value={d.suggest_reason} onChange={(e) => setD({ ...d, suggest_reason: e.target.value })} />
        </div>
        <TextInput label="Suggest from age" type="number" min={0} value={d.min_age} onChange={(e) => setD({ ...d, min_age: e.target.value })} />
        <Select label="Suggest to" value={d.gender} onChange={(e) => setD({ ...d, gender: e.target.value })}>
          <option value="">Anyone</option>
          <option value="female">Women</option>
          <option value="male">Men</option>
        </Select>
      </div>
      <div className="mt-4 flex gap-2">
        <Button onClick={() => save.mutate()} disabled={!d.name || !d.price || save.isPending}>
          Save add-on
        </Button>
        <Button variant="secondary" onClick={onDone}>
          Discard
        </Button>
      </div>
      <ErrorNote error={save.error} />
    </Panel>
  );
}

export function Packages() {
  const bot = useBotName();
  const qc = useQueryClient();
  const packages = useQuery({ queryKey: ["packages"], queryFn: () => api.get<Package[]>("/api/packages") });
  const addOns = useQuery({ queryKey: ["add-ons"], queryFn: () => api.get<AddOn[]>("/api/add-ons") });
  const [editing, setEditing] = useState<Draft | null>(null);
  const [newAddOn, setNewAddOn] = useState(false);
  const toggle = useMutation({
    mutationFn: ({ kind, id, active }: { kind: "packages" | "add-ons"; id: string; active: boolean }) => api.patch(`/api/${kind}/${id}`, { is_active: active }),
    onSuccess: (_, v) => qc.invalidateQueries({ queryKey: [v.kind] }),
  });
  const name = (id: string | null) => (id ? (packages.data?.find((p) => p.id === id)?.name ?? "—") : "All packages");
  return (
    <>
      <PageHeader
        title="Packages"
        description={`Screening and check-up packages patients can book. ${bot} only offers active ones, with today's prices and open slots.`}
        actions={
          <>
            <Button variant="secondary" onClick={() => setNewAddOn(true)}>
              New add-on
            </Button>
            <Button onClick={() => setEditing(blank)}>New package</Button>
          </>
        }
      />
      {editing && (
        <div className="mb-6">
          <PackageForm key={editing.id ?? "new"} initial={editing} onDone={() => setEditing(null)} />
        </div>
      )}
      {newAddOn && (
        <div className="mb-6">
          <AddOnForm packages={packages.data ?? []} onDone={() => setNewAddOn(false)} />
        </div>
      )}
      <Table head={["Package", "Category", "Price", "Duration", "Who it's for", "Status", ""]} empty={packages.data?.length === 0 && <Empty>No packages yet.</Empty>}>
        {packages.data?.map((p) => (
          <tr key={p.id}>
            <td>
              <div className="font-medium text-ink">{p.name}</div>
              <div className="line-clamp-1 max-w-md text-xs text-muted">{p.description}</div>
            </td>
            <td>{p.category}</td>
            <td className="whitespace-nowrap">S${p.price}</td>
            <td>{p.duration_minutes ? `${(p.duration_minutes / 60).toFixed(1).replace(".0", "")} h` : "—"}</td>
            <td className="max-w-xs text-xs">{p.eligibility ?? "—"}</td>
            <td>
              <button type="button" onClick={() => toggle.mutate({ kind: "packages", id: p.id, active: !p.is_active })} aria-label={`${p.is_active ? "Deactivate" : "Activate"} ${p.name}`}>
                <StatusBadge status={p.is_active ? "active" : "inactive"} />
              </button>
            </td>
            <td className="text-right">
              <button type="button" className="text-sm font-medium text-burgundy-800 underline" onClick={() =>
                  setEditing({
                    ...p,
                    duration_minutes: p.duration_minutes ? String(p.duration_minutes) : "",
                    min_age: p.min_age != null ? String(p.min_age) : "",
                    max_age: p.max_age != null ? String(p.max_age) : "",
                  })
                }>
                Edit
              </button>
            </td>
          </tr>
        ))}
      </Table>
      <h2 className="mb-3 mt-8 text-lg font-semibold text-ink">Add-ons</h2>
      <Table head={["Add-on", "Applies to", "Suggested to", "Price", "Status"]} empty={addOns.data?.length === 0 && <Empty>No add-ons yet.</Empty>}>
        {addOns.data?.map((a) => (
          <tr key={a.id}>
            <td>
              <div className="font-medium text-ink">{a.name}</div>
              <div className="text-xs text-muted">{a.suggest_reason ?? a.description}</div>
            </td>
            <td>{name(a.package_id)}</td>
            <td className="text-xs">
              {[a.gender === "female" ? "Women" : a.gender === "male" ? "Men" : null, a.min_age ? `${a.min_age}+` : null].filter(Boolean).join(", ") || "Anyone"}
            </td>
            <td>S${a.price}</td>
            <td>
              <button type="button" onClick={() => toggle.mutate({ kind: "add-ons", id: a.id, active: !a.is_active })} aria-label={`${a.is_active ? "Deactivate" : "Activate"} ${a.name}`}>
                <StatusBadge status={a.is_active ? "active" : "inactive"} />
              </button>
            </td>
          </tr>
        ))}
      </Table>
    </>
  );
}
