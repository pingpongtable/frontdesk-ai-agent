import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@workspace/ui";
import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Avatar, Empty, ErrorNote, Notice, PageHeader, Panel, Select, StatusBadge, Table, TextInput } from "../components/ui";
import { formatDate } from "../format";
import type { Account, Role } from "../types";

function randomPassword(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(9));
  return btoa(String.fromCharCode(...bytes)).replace(/[+/=]/g, "x");
}

export function Team() {
  const { me, can } = useAuth();
  const qc = useQueryClient();
  const manager = can("owner", "admin");
  const accounts = useQuery({ queryKey: ["accounts"], queryFn: () => api.get<Account[]>("/api/accounts"), enabled: manager });
  const refresh = () => qc.invalidateQueries({ queryKey: ["accounts"] });
  const update = useMutation({ mutationFn: ({ id, body }: { id: string; body: Partial<Account> }) => api.patch(`/api/accounts/${id}`, body), onSuccess: refresh });
  const [temp, setTemp] = useState<{ email: string; password: string } | null>(null);
  const reset = useMutation({
    mutationFn: (a: Account) => api.post<{ temporary_password: string }>(`/api/accounts/${a.id}/reset-password`).then((r) => ({ email: a.email, password: r.temporary_password })),
    onSuccess: setTemp,
  });
  const [invite, setInvite] = useState({ email: "", full_name: "", role: "agent" as Role });
  const create = useMutation({
    mutationFn: async () => {
      const password = randomPassword();
      await api.post("/api/accounts", { ...invite, password });
      return { email: invite.email, password };
    },
    onSuccess: (r) => {
      setTemp(r);
      setInvite({ email: "", full_name: "", role: "agent" });
      void refresh();
    },
  });
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const change = useMutation({ mutationFn: () => api.post("/api/auth/password", pw), onSuccess: () => setPw({ current_password: "", new_password: "" }) });

  return (
    <>
      <PageHeader title="Team & account" description="Staff who can sign in to this admin, and your own account." />
      {temp && (
        <div className="mb-4">
          <Notice>
            One-time password for {temp.email}: <code className="font-semibold">{temp.password}</code> — share it privately; they can change it under My account.
          </Notice>
        </div>
      )}
      <div className="grid gap-6 xl:grid-cols-[2fr_1fr]">
        <div className="flex flex-col gap-6">
          {manager && (
            <Table head={["Name", "Role", "Status", "Last active", ""]} empty={accounts.data?.length === 0 && <Empty>No accounts.</Empty>}>
              {accounts.data?.map((a) => (
                <tr key={a.id}>
                  <td>
                    <div className="flex items-center gap-3">
                      <Avatar name={a.full_name} />
                      <div>
                        <div className="font-medium">
                          {a.full_name}
                          {a.id === me?.id && " (you)"}
                        </div>
                        <div className="text-xs text-muted">{a.email}</div>
                      </div>
                    </div>
                  </td>
                  <td>
                    <label className="sr-only" htmlFor={`role-${a.id}`}>
                      Role for {a.full_name}
                    </label>
                    <select
                      id={`role-${a.id}`}
                      value={a.role}
                      disabled={a.id === me?.id || (a.role === "owner" && me?.role !== "owner")}
                      onChange={(e) => update.mutate({ id: a.id, body: { role: e.target.value as Role } })}
                      className="min-h-9 rounded-lg border border-line bg-white px-2 text-sm"
                    >
                      <option value="agent">Agent</option>
                      <option value="admin">Admin</option>
                      {me?.role === "owner" && <option value="owner">Owner</option>}
                    </select>
                  </td>
                  <td>
                    <StatusBadge status={a.is_active ? "active" : "inactive"} />
                  </td>
                  <td className="whitespace-nowrap">{formatDate(a.last_login_at)}</td>
                  <td className="whitespace-nowrap text-right">
                    {a.id !== me?.id && (
                      <>
                        <button type="button" className="mr-3 text-sm font-medium text-burgundy-800 underline" onClick={() => reset.mutate(a)}>
                          Reset password
                        </button>
                        <button type="button" className="text-sm underline" onClick={() => update.mutate({ id: a.id, body: { is_active: !a.is_active } })}>
                          {a.is_active ? "Disable" : "Enable"}
                        </button>
                      </>
                    )}
                  </td>
                </tr>
              ))}
            </Table>
          )}
          <ErrorNote error={update.error ?? reset.error} />
          <Panel title="What each role can do">
            <dl className="grid gap-3 text-sm md:grid-cols-3">
              <div>
                <dt className="font-semibold">Owner</dt>
                <dd className="text-muted">Everything, including other owners.</dd>
              </div>
              <div>
                <dt className="font-semibold">Admin</dt>
                <dd className="text-muted">Settings, models, knowledge base, packages, team. Can&apos;t change the owner.</dd>
              </div>
              <div>
                <dt className="font-semibold">Agent</dt>
                <dd className="text-muted">Inbox, appointments, schedule, tickets and patients. Can take over and reply.</dd>
              </div>
            </dl>
          </Panel>
        </div>
        <div className="flex flex-col gap-6">
          {manager && (
            <Panel title="Add a teammate">
              <div className="flex flex-col gap-3">
                <TextInput label="Name" value={invite.full_name} onChange={(e) => setInvite({ ...invite, full_name: e.target.value })} />
                <TextInput label="Email" type="email" value={invite.email} onChange={(e) => setInvite({ ...invite, email: e.target.value })} />
                <Select label="Role" value={invite.role} onChange={(e) => setInvite({ ...invite, role: e.target.value as Role })}>
                  <option value="agent">Agent</option>
                  <option value="admin">Admin</option>
                </Select>
                <div>
                  <Button onClick={() => create.mutate()} disabled={!invite.email || !invite.full_name || create.isPending}>
                    Create account
                  </Button>
                </div>
                <p className="text-xs text-muted">A one-time password is shown here to pass on (email invites come with the email provider).</p>
                <ErrorNote error={create.error} />
              </div>
            </Panel>
          )}
          <Panel title="My account">
            <div className="flex flex-col gap-3">
              <p className="text-sm">
                {me?.full_name} · {me?.email}
              </p>
              <TextInput label="Current password" type="password" autoComplete="current-password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} />
              <TextInput label="New password" type="password" autoComplete="new-password" minLength={8} value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} />
              <div>
                <Button onClick={() => change.mutate()} disabled={!pw.current_password || pw.new_password.length < 8 || change.isPending}>
                  Change password
                </Button>
              </div>
              {change.isSuccess && <Notice>Password changed.</Notice>}
              <ErrorNote error={change.error} />
            </div>
          </Panel>
        </div>
      </div>
    </>
  );
}
