"use client";
import { useState } from "react";
import { useUser } from "@/components/shell";
import { Status } from "@/components/status";
import { Button, Dialog, Field, Notice, Options, Page, Panel, Ready, formValues, useSubmit } from "@/components/ui";
import { api, useApi } from "@/lib/api";
import type { User } from "@/lib/types";

const ROLES = { staff: "Staff", client: "Client, read only", admin: "Administrator" };
type Brief = { id: number; legal_name: string };

function UserDialog({ value, companies, onDone }: { value?: User; companies: Brief[]; onDone: () => void }) {
  const me = useUser();
  const [role, setRole] = useState<string>(value?.role ?? "staff");
  const [ids, setIds] = useState(new Set(value?.company_ids));
  const { busy, error, onSubmit } = useSubmit(async (form) => {
    const { active, ...v } = formValues(form);
    const body = { ...v, role, company_ids: role === "admin" ? [] : [...ids] };
    await api(value ? `/users/${value.id}` : "/users", { method: value ? "PATCH" : "POST", body: value ? { ...body, active: active === "on" } : body });
    onDone();
  });
  return (
    <Dialog title={value ? value.email : "Add user"} onClose={onDone}>
      <form method="post" onSubmit={onSubmit} className="space-y-4">
        <Field label="Name" required><input name="name" maxLength={200} defaultValue={value?.name} /></Field>
        {!value && <Field label="Email" required><input name="email" type="email" autoComplete="off" /></Field>}
        <Field label="Role" required hint={{ admin: "Sees every client and manages users and rules.", staff: "Works on assigned clients only.", client: "Can view assigned companies but not change them." }[role]}><select value={role} disabled={value?.id === me.id} onChange={(e) => setRole(e.target.value)}><Options from={ROLES} /></select></Field>
        <Field label={value ? "New password" : "Password"} required={!value} hint={value ? "Leave empty to keep the current one." : "At least 12 characters. Pass it on safely; the app does not send email."}><input name="password" type="password" minLength={12} autoComplete="new-password" /></Field>
        {role !== "admin" && <fieldset><legend className="mb-1 text-sm font-semibold">Clients this user can open</legend>{companies.length ? <div className="max-h-52 overflow-y-auto rounded-md border border-line p-2">{companies.map((c) => <label key={c.id} className="flex min-h-9 items-center gap-2"><input type="checkbox" className="size-4 accent-brand" checked={ids.has(c.id)} onChange={() => { const n = new Set(ids); if (!n.delete(c.id)) n.add(c.id); setIds(n); }} />{c.legal_name}</label>)}</div> : <p className="text-soft">Add a client first.</p>}</fieldset>}
        {value && value.id !== me.id ? <label className="flex items-center gap-2"><input type="checkbox" name="active" className="size-4 accent-brand" defaultChecked={value.active} />Can sign in</label> : value && <input type="hidden" name="active" value="on" />}
        {error && <Notice tone="bad">{error}</Notice>}
        <Button type="submit" kind="primary" busy={busy}>Save user</Button>
      </form>
    </Dialog>
  );
}

export default function Users() {
  const users = useApi<User[]>("/users");
  const active = useApi<Brief[]>("/companies");
  const archived = useApi<Brief[]>("/companies?archived=true");
  const companies = [...(active.data ?? []), ...(archived.data ?? [])];
  const [open, setOpen] = useState<User | "new" | null>(null);
  return (
    <Page title="Users" lead="Staff and client accounts open only the companies ticked for them." actions={<Button kind="primary" onClick={() => setOpen("new")}>Add user</Button>}>
      <Panel flush><Ready of={users}>{(rows) => <table className="grid-table"><thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Clients</th><th>Access</th><th /></tr></thead>
        <tbody>{rows.map((u) => <tr key={u.id}><td className="font-semibold">{u.name}</td><td>{u.email}</td><td>{ROLES[u.role]}</td><td>{u.role === "admin" ? "All" : u.company_ids?.map((i) => companies.find((c) => c.id === i)?.legal_name).filter(Boolean).join(", ") || "None"}</td><td><Status value={u.active ? "Active" : "NO"} label={u.active ? "Active" : "Turned off"} /></td><td className="text-right"><Button small onClick={() => setOpen(u)}>Edit</Button></td></tr>)}</tbody></table>}</Ready></Panel>
      {open && <UserDialog value={open === "new" ? undefined : open} companies={companies} onDone={() => { setOpen(null); void users.reload(); }} />}
    </Page>
  );
}
