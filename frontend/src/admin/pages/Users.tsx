import { useEffect, useState } from "react";
import { KeyRound, Pencil, Plus, Save, UserPlus } from "lucide-react";
import * as api from "../../api/admin";
import { errorMessage } from "../../api/errors";
import type { RoleOut, UserRow } from "../../api/types";
import { useAuth } from "../AdminApp";
import { useLoad } from "../useLoad";
import { Avatar, Badge, Button, Card, Drawer, Field, Modal, PageHeader, Table, Tabs, Toggle, useToast } from "../ui";

export const PERMISSION_LABEL: Record<string, string> = {
  "visit.approve": "Menyetujui / menolak kunjungan",
  "visit.checkin": "Check-in pengunjung",
  "visit.checkout": "Check-out pengunjung",
  "visitor.edit": "Mengubah data pengunjung",
  "visitor.view_id": "Melihat NIK & kartu identitas (tercatat)",
  "master.manage": "Mengelola master data",
  "user.manage": "Mengelola pengguna",
  "role.manage": "Mengelola peran & izin",
  "report.export": "Laporan & ekspor",
  "audit.view": "Melihat log aktivitas",
};

type Tab = "users" | "roles";

export function UsersPage() {
  const { can } = useAuth();
  const [tab, setTab] = useState<Tab>(can("user.manage") ? "users" : "roles");
  const { data: roles, reload: reloadRoles } = useLoad(() => (can("role.manage") || can("user.manage") ? api.roles() : Promise.resolve([] as RoleOut[])));
  const items = [
    ...(can("user.manage") ? [{ id: "users" as Tab, label: "Pengguna" }] : []),
    ...(can("role.manage") ? [{ id: "roles" as Tab, label: "Peran & izin" }] : []),
  ];
  return (
    <>
      <PageHeader title="Pengguna & Peran" sub="Akun petugas dan izin tiap peran. Server memeriksa izin di setiap tindakan." />
      {items.length > 1 && <div className="a-toolbar plain"><Tabs<Tab> value={tab} onChange={setTab} items={items} /></div>}
      {tab === "users" ? <UsersTab roles={roles ?? []} /> : <RolesTab roles={roles ?? []} onChanged={reloadRoles} />}
    </>
  );
}

function UsersTab({ roles }: { roles: RoleOut[] }) {
  const { data, error, reload } = useLoad(api.users);
  const [editing, setEditing] = useState<UserRow | "new" | null>(null);
  return (
    <>
      <div className="a-row end"><Button kind="navy" icon={<UserPlus size={18} />} onClick={() => setEditing("new")}>Tambah pengguna</Button></div>
      {error && <p className="a-error block">{error}</p>}
      <Card pad={false}>
        <Table
          rows={data?.items ?? []}
          onRowClick={setEditing}
          columns={[
            { key: "n", header: "Nama", render: (u) => <div className="a-person"><Avatar name={u.name} size={36} /><div><b>{u.name}</b><span>@{u.username}</span></div></div> },
            { key: "r", header: "Peran", render: (u) => <Badge tone={u.role_code === "SUPER_ADMIN" ? "navy" : "blue"}>{roles.find((r) => r.id === u.role_id)?.name ?? u.role_code}</Badge> },
            { key: "s", header: "Status", width: 120, render: (u) => (u.active ? <Badge tone="green">Aktif</Badge> : <Badge>Nonaktif</Badge>) },
            { key: "e", header: "", width: 60, align: "right", render: () => <Pencil size={16} className="a-row-ico" /> },
          ]}
        />
      </Card>
      {editing && <UserForm key={editing === "new" ? "new" : editing.id} initial={editing === "new" ? null : editing} roles={roles}
        onClose={() => setEditing(null)} onSaved={reload} />}
    </>
  );
}

function UserForm({ initial, roles, onClose, onSaved }: { initial: UserRow | null; roles: RoleOut[]; onClose: () => void; onSaved: () => void }) {
  const { user: me } = useAuth();
  const toast = useToast();
  const [name, setName] = useState(initial?.name ?? "");
  const [username, setUsername] = useState(initial?.username ?? "");
  const [roleId, setRoleId] = useState(initial?.role_id ?? roles.find((r) => r.code === "SECURITY")?.id ?? roles[0]?.id ?? 0);
  const [active, setActive] = useState(initial?.active ?? true);
  const [password, setPassword] = useState("");
  const [resetting, setResetting] = useState(false);
  const [busy, setBusy] = useState(false);
  const isMe = initial?.id === me.id;

  const run = async (fn: () => Promise<unknown>, msg: string) => {
    if (busy) return;
    setBusy(true);
    try {
      await fn();
      toast(msg);
      onSaved();
      onClose();
    } catch (e) {
      toast(errorMessage(e), "err");
      setBusy(false);
    }
  };
  const save = () =>
    initial
      ? run(() => api.updateUser(initial.id, { name: name.trim(), role_id: roleId, active }), "Perubahan disimpan")
      : run(() => api.createUser({ username: username.trim(), name: name.trim(), role_id: roleId, password }), `Pengguna ${username} dibuat`);

  return (
    <>
      <Drawer open onClose={onClose} title={initial ? initial.name : "Tambah pengguna"}
        footer={<><Button onClick={onClose}>Batal</Button><Button kind="primary" disabled={busy} onClick={save}>Simpan</Button></>}>
        <div className="a-form">
          <Field label="Nama lengkap"><input className="a-input" value={name} onChange={(e) => setName(e.target.value)} /></Field>
          <Field label="Username" hint={initial ? undefined : "Huruf, angka, titik, garis bawah, minus"}>
            <input className="a-input" value={username} disabled={Boolean(initial)} onChange={(e) => setUsername(e.target.value)} />
          </Field>
          {!initial && (
            <Field label="Kata sandi awal" hint="Minimal 10 karakter">
              <input className="a-input" type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
            </Field>
          )}
          <Field label="Peran">
            <select className="a-input" value={roleId} disabled={isMe} onChange={(e) => setRoleId(Number(e.target.value))}>
              {roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            </select>
          </Field>
          {isMe && <span className="a-hint">Anda tidak dapat mengubah peran atau status akun sendiri.</span>}
          <div className="a-field row">
            <span className="a-label">Akun aktif</span>
            <Toggle on={active} label="Akun aktif" onChange={(v) => (isMe ? toast("Tidak dapat menonaktifkan akun sendiri", "err") : setActive(v))} />
          </div>
          {initial && <Button icon={<KeyRound size={16} />} onClick={() => { setPassword(""); setResetting(true); }}>Atur ulang kata sandi</Button>}
        </div>
      </Drawer>
      <Modal open={resetting} onClose={() => setResetting(false)} title="Kata sandi baru"
        footer={<><Button onClick={() => setResetting(false)}>Batal</Button>
          <Button kind="primary" disabled={busy || password.length < 10} onClick={() => initial && run(() => api.resetPassword(initial.id, password), "Kata sandi diganti; sesi lama pengguna berakhir")}>Simpan</Button></>}>
        <Field label="Kata sandi baru" hint="Minimal 10 karakter. Semua sesi pengguna ini akan berakhir.">
          <input className="a-input" type="password" autoComplete="new-password" autoFocus value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
      </Modal>
    </>
  );
}

function RolesTab({ roles, onChanged }: { roles: RoleOut[]; onChanged: () => void }) {
  const toast = useToast();
  const { data: perms } = useLoad(api.permissions);
  const [grants, setGrants] = useState<Record<number, Set<string>>>({});
  const [adding, setAdding] = useState(false);
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => setGrants(Object.fromEntries(roles.map((r) => [r.id, new Set(r.permissions)]))), [roles]);

  const toggle = (roleId: number, p: string) =>
    setGrants((g) => {
      const s = new Set(g[roleId]);
      s.has(p) ? s.delete(p) : s.add(p);
      return { ...g, [roleId]: s };
    });
  const dirty = (r: RoleOut) => grants[r.id] && (grants[r.id].size !== r.permissions.length || r.permissions.some((p) => !grants[r.id].has(p)));
  const run = async (fn: () => Promise<unknown>, msg: string) => {
    if (busy) return;
    setBusy(true);
    try {
      await fn();
      toast(msg);
      onChanged();
      setAdding(false);
    } catch (e) {
      toast(errorMessage(e), "err");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card pad={false} title="Matriks izin" actions={<Button small kind="navy" icon={<Plus size={16} />} onClick={() => setAdding(true)}>Peran baru</Button>}>
      <div className="a-table-wrap">
        <table className="a-table a-matrix">
          <thead>
            <tr>
              <th>Izin</th>
              {roles.map((r) => <th key={r.id} style={{ textAlign: "center" }}>{r.name}{r.is_system && <><br /><Badge tone="navy">sistem</Badge></>}</th>)}
            </tr>
          </thead>
          <tbody>
            {perms?.map((p) => (
              <tr key={p}>
                <td>{PERMISSION_LABEL[p] ?? p}<br /><code className="a-muted small">{p}</code></td>
                {roles.map((r) => (
                  <td key={r.id} style={{ textAlign: "center" }}>
                    <input type="checkbox" aria-label={`${r.name}: ${p}`} checked={grants[r.id]?.has(p) ?? false}
                      disabled={r.is_system && (p === "user.manage" || p === "role.manage")} onChange={() => toggle(r.id, p)} />
                  </td>
                ))}
              </tr>
            ))}
            <tr>
              <td />
              {roles.map((r) => (
                <td key={r.id} style={{ textAlign: "center" }}>
                  <Button small kind="primary" icon={<Save size={14} />} disabled={!dirty(r) || busy}
                    onClick={() => run(() => api.updateRole(r.id, { name: r.name, permissions: [...grants[r.id]] }), `Izin ${r.name} disimpan`)}>Simpan</Button>
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
      <Modal open={adding} onClose={() => setAdding(false)} title="Peran baru"
        footer={<><Button onClick={() => setAdding(false)}>Batal</Button>
          <Button kind="primary" disabled={busy} onClick={() => run(() => api.createRole({ code: code.trim().toUpperCase(), name: name.trim(), permissions: [] }), `Peran ${name} dibuat`)}>Buat</Button></>}>
        <Field label="Kode" hint="Huruf besar dan garis bawah, mis. AUDITOR"><input className="a-input" value={code} onChange={(e) => setCode(e.target.value)} /></Field>
        <Field label="Nama"><input className="a-input" value={name} onChange={(e) => setName(e.target.value)} /></Field>
      </Modal>
    </Card>
  );
}
