import { useState } from "react";
import { KeyRound, Pencil, UserPlus } from "lucide-react";
import { actions, uid, useDb, type Role, type User } from "../../prototype/store";
import { ROLE_LABEL, useAuth } from "../AdminApp";
import { Avatar, Badge, Button, Card, Drawer, Field, PageHeader, Table, Toggle, useToast } from "../ui";

const ROLE_HINT: Record<Role, string> = {
  SUPER_ADMIN: "Semua menu termasuk pengguna dan master data.",
  SEKSI_PKL: "Persetujuan kunjungan, pengunjung, laporan, log.",
  SECURITY: "Hanya check-in / check-out kunjungan hari ini.",
};

export function UsersPage() {
  const db = useDb();
  const [editing, setEditing] = useState<User | null>(null);

  return (
    <>
      <PageHeader
        title="Pengguna"
        sub="Akun petugas yang dapat masuk ke aplikasi ini."
        actions={<Button kind="navy" icon={<UserPlus size={18} />} onClick={() => setEditing({ id: uid(), name: "", username: "", role: "SECURITY", active: true })}>Tambah pengguna</Button>}
      />
      <Card pad={false}>
        <Table
          rows={db.users}
          onRowClick={setEditing}
          columns={[
            { key: "n", header: "Nama", render: (u) => <div className="a-person"><Avatar name={u.name} size={36} /><div><b>{u.name}</b><span>@{u.username}</span></div></div> },
            { key: "r", header: "Peran", render: (u) => <Badge tone={u.role === "SUPER_ADMIN" ? "navy" : u.role === "SEKSI_PKL" ? "blue" : "gray"}>{ROLE_LABEL[u.role]}</Badge> },
            { key: "s", header: "Status", width: 120, render: (u) => (u.active ? <Badge tone="green">Aktif</Badge> : <Badge>Nonaktif</Badge>) },
            { key: "e", header: "", width: 60, align: "right", render: () => <Pencil size={16} className="a-row-ico" /> },
          ]}
        />
      </Card>
      {editing && <UserForm key={editing.id} initial={editing} onClose={() => setEditing(null)} />}
    </>
  );
}

function UserForm({ initial, onClose }: { initial: User; onClose: () => void }) {
  const db = useDb();
  const { user: me } = useAuth();
  const toast = useToast();
  const [u, setU] = useState(initial);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const isNew = !db.users.some((x) => x.id === u.id);
  const isMe = u.id === me.id;

  const save = () => {
    const e: Record<string, string> = {};
    if (u.name.trim().length < 3) e.name = "Minimal 3 huruf";
    if (!/^[a-z0-9._]{3,30}$/.test(u.username)) e.username = "3–30 karakter: huruf kecil, angka, titik, garis bawah";
    else if (db.users.some((x) => x.id !== u.id && x.username === u.username)) e.username = "Username sudah dipakai";
    setErrors(e);
    if (Object.keys(e).length) return;
    actions.saveUser({ ...u, name: u.name.trim() }, me.name);
    toast(isNew ? `Pengguna ${u.username} dibuat` : "Perubahan disimpan");
    onClose();
  };

  return (
    <Drawer
      open
      onClose={onClose}
      title={isNew ? "Tambah pengguna" : u.name}
      footer={<><Button onClick={onClose}>Batal</Button><Button kind="primary" onClick={save}>Simpan</Button></>}
    >
      <div className="a-form">
        <Field label="Nama lengkap" error={errors.name}><input className="a-input" value={u.name} onChange={(e) => setU({ ...u, name: e.target.value })} /></Field>
        <Field label="Username" error={errors.username}><input className="a-input" value={u.username} onChange={(e) => setU({ ...u, username: e.target.value.toLowerCase() })} /></Field>
        <div className="a-field">
          <span className="a-label">Peran</span>
          <div className="a-role-pick">
            {(Object.keys(ROLE_LABEL) as Role[]).map((r) => (
              <button type="button" key={r} className={u.role === r ? "on" : ""} disabled={isMe} onClick={() => setU({ ...u, role: r })}>
                <b>{ROLE_LABEL[r]}</b>
                <span>{ROLE_HINT[r]}</span>
              </button>
            ))}
          </div>
          {isMe && <span className="a-hint">Anda tidak dapat mengubah peran akun sendiri.</span>}
        </div>
        <div className="a-field row">
          <span className="a-label">Akun aktif</span>
          <Toggle on={u.active} label="Akun aktif" onChange={(v) => (isMe ? toast("Tidak dapat menonaktifkan akun sendiri", "err") : setU({ ...u, active: v }))} />
        </div>
        {!isNew && (
          <Button icon={<KeyRound size={16} />} onClick={() => toast("Prototipe: tautan atur ulang kata sandi dikirim oleh backend")}>
            Atur ulang kata sandi
          </Button>
        )}
      </div>
    </Drawer>
  );
}
