import { useEffect, useState } from "react";
import { KeyRound, Pencil, Plus, Save, Trash2, UserPlus } from "lucide-react";
import * as api from "../../api/admin";
import { errorMessage } from "../../api/errors";
import type { RoleOut, UserRow } from "../../api/types";
import { useAuth } from "../AdminApp";
import { ApiKeysTab } from "./ApiKeys";
import { BuildingTab } from "./Building";
import { useLoad } from "../useLoad";
import { EntityCell, TextCell } from "../cells";
import { humanize, roleLabel } from "../labels";
import { Badge, Button, Card, Field, fmtAgo, fmtDateTime, Modal, PageHeader, PasswordInput, Table, Tabs, useToast } from "../ui";

export const PERMISSION_LABEL: Record<string, string> = {
  "visit.approve": "Menyetujui / menolak kunjungan",
  "visit.checkin": "Check-in pengunjung",
  "visit.checkout": "Check-out pengunjung",
  "visit.invite": "Mendaftarkan tamu dari admin",
  "visitor.edit": "Mengubah data pengunjung",
  "visitor.view_id": "Melihat NIK & kartu identitas (tercatat)",
  "master.manage": "Mengelola master data",
  "user.manage": "Mengelola pengguna",
  "role.manage": "Mengelola role & permission",
  "report.export": "Laporan & ekspor",
  "audit.view": "Melihat log aktivitas",
};

type Tab = "users" | "roles" | "keys" | "building";

export function UsersPage() {
  const { can } = useAuth();
  const [tab, setTab] = useState<Tab>(can("user.manage") ? "users" : "roles");
  const { data: roles, reload: reloadRoles } = useLoad(() => (can("role.manage") || can("user.manage") ? api.roles() : Promise.resolve([] as RoleOut[])));
  const items = [
    ...(can("user.manage") ? [{ id: "users" as Tab, label: "Pengguna" }] : []),
    ...(can("role.manage") ? [{ id: "roles" as Tab, label: "Role & Permission" }] : []),
    ...(can("user.manage") ? [{ id: "keys" as Tab, label: "Access Keys" }] : []),
    ...(can("user.manage") ? [{ id: "building" as Tab, label: "Kartu Visitor" }] : []),
  ];
  return (
    <>
      <PageHeader title="Pengguna & Role" sub="Kelola akun petugas, hak akses, kiosk token, API key, dan koneksi Kartu Visitor." />
      {items.length > 1 && <div className="a-toolbar plain"><Tabs<Tab> value={tab} onChange={setTab} items={items} /></div>}
      {tab === "users" ? <UsersTab roles={roles ?? []} /> : tab === "keys" ? <ApiKeysTab /> : tab === "building" ? <BuildingTab />
        : <RolesTab roles={roles ?? []} onChanged={reloadRoles} />}
    </>
  );
}

function UsersTab({ roles }: { roles: RoleOut[] }) {
  const { user: me } = useAuth();
  const toast = useToast();
  const { data, error, reload } = useLoad(api.users);
  const [editing, setEditing] = useState<UserRow | "new" | null>(null);
  const [deleting, setDeleting] = useState<UserRow | null>(null);
  const [busy, setBusy] = useState(false);
  const remove = async (u: UserRow) => {
    if (busy) return;
    setBusy(true);
    try {
      await api.deleteUser(u.id);
      toast(`Akun ${u.name} dihapus`);
      setDeleting(null);
      reload();
    } catch (e) {
      toast(errorMessage(e), "err");
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      {error && <p className="a-error block">{error}</p>}
      <Card pad={false} title="Akun petugas" actions={<Button small kind="navy" icon={<UserPlus size={16} />} onClick={() => setEditing("new")}>Tambah pengguna</Button>}>
        <Table
          rows={data?.items ?? []}
          id="users"
          onRowClick={setEditing}
          columns={[
            { key: "n", header: "Nama", render: (u) => <EntityCell name={u.name} sub={`@${u.username}`} /> },
            { key: "r", header: "Role", render: (u) => <TextCell value={roles.find((r) => r.id === u.role_id)?.name ?? roleLabel(u.role_code)} /> },
            { key: "e", header: "", width: 96, align: "right", render: (u) => (
              <span className="a-row tight end">
                <Pencil size={16} className="a-row-ico" aria-hidden />
                {u.id === me.id ? <span className="a-icon-btn" style={{ visibility: "hidden" }} aria-hidden /> /* keeps pencils aligned */ : (
                  <button type="button" className="a-icon-btn danger" aria-label={`Hapus akun ${u.name}`} title="Hapus akun"
                    onClick={(e) => { e.stopPropagation(); setDeleting(u); }}>
                    <Trash2 size={16} />
                  </button>
                )}
              </span>
            ) },
          ]}
        />
      </Card>
      {editing && <UserForm key={editing === "new" ? "new" : editing.id} initial={editing === "new" ? null : editing} roles={roles}
        onClose={() => setEditing(null)} onSaved={reload} />}
      <Modal open={Boolean(deleting)} onClose={() => setDeleting(null)} title={`Hapus akun ${deleting?.name ?? ""}?`}
        footer={<><Button onClick={() => setDeleting(null)}>Batal</Button>
          <Button kind="danger" disabled={busy} onClick={() => deleting && remove(deleting)}>Hapus</Button></>}>
        <p>Riwayat tetap tersimpan.</p>
      </Modal>
    </>
  );
}

function UserForm({ initial, roles, onClose, onSaved }: { initial: UserRow | null; roles: RoleOut[]; onClose: () => void; onSaved: () => void }) {
  const { user: me } = useAuth();
  const toast = useToast();
  const [name, setName] = useState(initial?.name ?? "");
  const [username, setUsername] = useState(initial?.username ?? "");
  const [roleId, setRoleId] = useState(initial?.role_id ?? roles.find((r) => r.code === "SECURITY")?.id ?? roles[0]?.id ?? 0);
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
  const create = () =>
    run(() => api.createUser({ username: username.trim(), name: name.trim(), role_id: roleId, password }), `Pengguna ${username} dibuat`);
  const save = () =>
    initial ? run(() => api.updateUser(initial.id, { name: name.trim(), role_id: roleId }), "Perubahan disimpan") : create();

  return (
    <>
      <Modal open medium onClose={onClose} title={initial ? initial.name : "Tambah pengguna"}
        sub={initial ? <><span>@{initial.username}</span>{isMe && <Badge tone="info">Akun Anda</Badge>}</> : "Akun petugas baru untuk masuk ke admin"}
        footer={<>
          {initial && <Button className="a-btn ghost a-push" icon={<KeyRound size={16} />} onClick={() => { setPassword(""); setResetting(true); }}>Atur ulang kata sandi</Button>}
          <Button onClick={onClose}>Batal</Button>
          <Button kind="primary" disabled={busy} onClick={save}>Simpan</Button>
        </>}>
        {initial && (
          <dl className="a-visit-facts">
            <div><dt>Status</dt><dd><span className="c-status"><i className={`c-dot ${initial.active ? "success" : "neutral"}`} aria-hidden />{initial.active ? "Aktif" : "Nonaktif"}</span></dd></div>
            <div><dt>Login terakhir</dt>
              <dd title={initial.last_login_at ? fmtDateTime(initial.last_login_at) : undefined}>{initial.last_login_at ? fmtAgo(initial.last_login_at) : "Belum pernah"}</dd></div>
          </dl>
        )}
        <div className="a-form">
          <div className="a-grid2">
            <div className={initial ? "full" : undefined}>{/* 3 fields when editing: name spans, username | role below */}
              <Field label="Nama lengkap"><input className="a-input" value={name} onChange={(e) => setName(e.target.value)} /></Field>
            </div>
            <Field label="Username" hint={initial ? undefined : "Huruf, angka, titik, garis bawah, minus"}>
              <input className="a-input" value={username} disabled={Boolean(initial)} onChange={(e) => setUsername(e.target.value)} />
            </Field>
            {!initial && (
              <Field label="Kata sandi awal" hint="Minimal 10 karakter">
                <PasswordInput autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
              </Field>
            )}
            <Field label="Role" hint={isMe ? "Anda tidak dapat mengubah role akun sendiri." : undefined}>
              <select className="a-input" value={roleId} disabled={isMe} onChange={(e) => setRoleId(Number(e.target.value))}>
                {roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
              </select>
            </Field>
          </div>
        </div>
      </Modal>
      <Modal open={resetting} onClose={() => setResetting(false)} title="Kata sandi baru"
        footer={<><Button onClick={() => setResetting(false)}>Batal</Button>
          <Button kind="primary" disabled={busy || password.length < 10} onClick={() => initial && run(() => api.resetPassword(initial.id, password), "Kata sandi diganti; sesi lama pengguna berakhir")}>Simpan</Button></>}>
        <Field label="Kata sandi baru" hint="Minimal 10 karakter. Semua sesi pengguna ini akan berakhir.">
          <PasswordInput autoComplete="new-password" autoFocus value={password} onChange={(e) => setPassword(e.target.value)} />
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
    <Card pad={false} title="Permission" actions={<Button small kind="navy" icon={<Plus size={16} />} onClick={() => setAdding(true)}>New Role</Button>}>
      <div className="a-table-wrap">
        <table className="a-table a-matrix">
          <thead>
            <tr>
              <th>Permission</th>
              {roles.map((r) => <th key={r.id} style={{ textAlign: "center" }}>{r.name}{r.is_system && <><br /><Badge>Sistem</Badge></>}</th>)}
            </tr>
          </thead>
          <tbody>
            {perms?.map((p) => (
              <tr key={p}>
                <td><TextCell value={PERMISSION_LABEL[p] ?? humanize(p)} /></td>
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
                    onClick={() => run(() => api.updateRole(r.id, { name: r.name, permissions: [...grants[r.id]] }), `Permission ${r.name} disimpan`)}>Simpan</Button>
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
      <Modal open={adding} onClose={() => setAdding(false)} title="New Role"
        footer={<><Button onClick={() => setAdding(false)}>Batal</Button>
          <Button kind="primary" disabled={busy} onClick={() => run(() => api.createRole({ code: code.trim().toUpperCase(), name: name.trim(), permissions: [] }), `Role ${name} dibuat`)}>Buat</Button></>}>
        <Field label="Kode" hint="Huruf besar dan garis bawah, mis. AUDITOR"><input className="a-input" value={code} onChange={(e) => setCode(e.target.value)} /></Field>
        <Field label="Nama"><input className="a-input" value={name} onChange={(e) => setName(e.target.value)} /></Field>
      </Modal>
    </Card>
  );
}
