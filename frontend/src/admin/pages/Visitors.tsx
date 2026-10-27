import { useMemo, useState } from "react";
import { Eye, EyeOff, Pencil, UserPlus } from "lucide-react";
import { actions, maskId, masterLabel, uid, useDb, type Visitor } from "../../prototype/store";
import type { IdType } from "../../types";
import { useAuth } from "../AdminApp";
import { Avatar, Badge, Button, Card, Drawer, Field, fmtDate, fmtRange, KV, PageHeader, SearchInput, StatusBadge, Table, useToast } from "../ui";

const ID_LABEL: Record<IdType, string> = { KTP: "KTP", SIM: "SIM", NIP: "NIP", PASPOR: "Paspor", LAINNYA: "Lainnya" };

function validate(v: Visitor) {
  const e: Record<string, string> = {};
  if (v.name.trim().length < 3) e.name = "Minimal 3 huruf";
  const n = v.idNumber.trim();
  if (v.idType === "KTP" && !/^\d{16}$/.test(n)) e.idNumber = "NIK harus 16 digit";
  if (v.idType === "SIM" && !/^\d{14,16}$/.test(n)) e.idNumber = "Nomor SIM 14–16 digit";
  if (v.idType === "PASPOR" && !/^[A-Z0-9]{6,9}$/i.test(n)) e.idNumber = "Nomor paspor 6–9 huruf/angka";
  if (!/^08\d{7,12}$/.test(v.phone.replace(/\D/g, "").replace(/^62/, "0"))) e.phone = "Contoh: 0812 3456 7890";
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v.email.trim())) e.email = "Format email belum benar";
  if (!v.company.trim()) e.company = "Wajib diisi";
  return e;
}

export function Visitors() {
  const db = useDb();
  const [q, setQ] = useState("");
  const [openId, setOpenId] = useState<string | null>(null);
  const [editing, setEditing] = useState<Visitor | null>(null);

  const stats = useMemo(() => {
    const m = new Map<string, { n: number; last: string }>();
    db.requests.forEach((r) => {
      const s = m.get(r.visitorId) ?? { n: 0, last: "" };
      m.set(r.visitorId, { n: s.n + 1, last: r.startDate > s.last ? r.startDate : s.last });
    });
    return m;
  }, [db.requests]);

  const rows = useMemo(() => {
    const s = q.trim().toLowerCase();
    return db.visitors
      .filter((v) => !s || [v.name, v.company, v.email, v.idNumber].some((x) => x.toLowerCase().includes(s)))
      .sort((a, b) => a.name.localeCompare(b.name));
  }, [db.visitors, q]);

  const blank = (): Visitor => ({ id: uid(), idType: "KTP", idNumber: "", name: "", phone: "", email: "", company: "", photo: null, createdAt: new Date().toISOString() });

  return (
    <>
      <PageHeader
        title="Pengunjung"
        sub="Data orang yang pernah mendaftar. Nomor identitas disamarkan di daftar."
        actions={<Button kind="navy" icon={<UserPlus size={18} />} onClick={() => setEditing(blank())}>Tambah pengunjung</Button>}
      />
      <Card pad={false}>
        <div className="a-toolbar">
          <span className="a-muted">{rows.length} pengunjung</span>
          <SearchInput value={q} onChange={setQ} placeholder="Cari nama, instansi, email, nomor identitas…" />
        </div>
        <Table
          rows={rows}
          onRowClick={(v) => setOpenId(v.id)}
          selectedId={openId}
          columns={[
            { key: "n", header: "Nama", render: (v) => <div className="a-person"><Avatar name={v.name} photo={v.photo} size={36} /><div><b>{v.name}</b><span>{v.email}</span></div></div> },
            { key: "i", header: "Identitas", render: (v) => <span className="a-row tight"><Badge tone="blue">{ID_LABEL[v.idType]}</Badge><code className="a-mono">{maskId(v.idNumber)}</code></span> },
            { key: "c", header: "Instansi", render: (v) => v.company },
            { key: "p", header: "No. HP", render: (v) => v.phone },
            { key: "k", header: "Kunjungan", align: "right", width: 110, render: (v) => stats.get(v.id)?.n ?? 0 },
            { key: "l", header: "Terakhir", width: 140, render: (v) => (stats.get(v.id)?.last ? fmtDate(stats.get(v.id)!.last) : "–") },
          ]}
        />
      </Card>

      {openId && <VisitorDrawer key={openId} id={openId} onClose={() => setOpenId(null)} onEdit={(v) => { setOpenId(null); setEditing(v); }} />}
      {editing && <VisitorForm key={editing.id} initial={editing} onClose={() => setEditing(null)} />}
    </>
  );
}

function VisitorDrawer({ id, onClose, onEdit }: { id: string; onClose: () => void; onEdit: (v: Visitor) => void }) {
  const db = useDb();
  const [reveal, setReveal] = useState(false);
  const v = db.visitors.find((x) => x.id === id)!;
  const reqs = db.requests.filter((r) => r.visitorId === id).sort((a, b) => b.startDate.localeCompare(a.startDate));
  const visits = db.attendance.filter((a) => reqs.some((r) => r.id === a.requestId)).length;

  return (
    <Drawer
      open
      onClose={onClose}
      title={v.name}
      sub={v.company}
      footer={<Button kind="navy" icon={<Pencil size={16} />} onClick={() => onEdit(v)}>Ubah data</Button>}
    >
      <div className="a-visitor-head">
        <Avatar name={v.name} photo={v.photo} size={96} />
        <div className="a-stats-inline compact">
          <div><b>{reqs.length}</b><span>Pendaftaran</span></div>
          <div><b>{visits}</b><span>Kali masuk</span></div>
        </div>
      </div>
      <Card>
        <KV k={ID_LABEL[v.idType]}>
          <span className="a-row tight">
            <code className="a-mono">{reveal ? v.idNumber : maskId(v.idNumber)}</code>
            <button className="a-link" onClick={() => setReveal(!reveal)}>{reveal ? <><EyeOff size={14} /> Sembunyikan</> : <><Eye size={14} /> Tampilkan</>}</button>
          </span>
        </KV>
        <KV k="No. HP">{v.phone}</KV>
        <KV k="Email">{v.email}</KV>
        <KV k="Terdaftar sejak">{fmtDate(v.createdAt)}</KV>
      </Card>
      <Card title="Riwayat pendaftaran" pad={false}>
        <ul className="a-list">
          {reqs.map((r) => (
            <li key={r.id} className="static">
              <code className="a-ticket">{r.ticket}</code>
              <div><b>{masterLabel(db.masters.purposes, r.purposeId)}</b><span>{fmtRange(r.startDate, r.endDate)} · {masterLabel(db.masters.floors, r.floorId)}</span></div>
              <StatusBadge status={r.status} />
            </li>
          ))}
        </ul>
      </Card>
    </Drawer>
  );
}

function VisitorForm({ initial, onClose }: { initial: Visitor; onClose: () => void }) {
  const db = useDb();
  const { user } = useAuth();
  const toast = useToast();
  const [v, setV] = useState(initial);
  const [tried, setTried] = useState(false);
  const isNew = !db.visitors.some((x) => x.id === initial.id);
  const errors = tried ? validate(v) : {};
  const set = (p: Partial<Visitor>) => setV({ ...v, ...p });

  const save = () => {
    setTried(true);
    const e = validate(v);
    const dup = db.visitors.find((x) => x.id !== v.id && x.idType === v.idType && x.idNumber === v.idNumber.trim());
    if (dup) return toast(`Nomor identitas sudah terdaftar atas nama ${dup.name}`, "err");
    if (Object.keys(e).length) return;
    actions.saveVisitor({ ...v, idNumber: v.idNumber.trim(), name: v.name.trim().toUpperCase() }, user.name);
    toast(isNew ? "Pengunjung ditambahkan" : "Perubahan disimpan");
    onClose();
  };

  return (
    <Drawer
      open
      onClose={onClose}
      title={isNew ? "Tambah pengunjung" : "Ubah data pengunjung"}
      footer={<><Button onClick={onClose}>Batal</Button><Button kind="primary" onClick={save}>Simpan</Button></>}
    >
      <div className="a-form">
        <Field label="Jenis identitas">
          <select className="a-input" value={v.idType} onChange={(e) => set({ idType: e.target.value as IdType })}>
            <option value="KTP">KTP</option><option value="SIM">SIM</option><option value="PASPOR">Paspor</option>
          </select>
        </Field>
        <Field label="Nomor identitas" error={errors.idNumber}><input className="a-input a-mono" value={v.idNumber} onChange={(e) => set({ idNumber: e.target.value })} /></Field>
        <Field label="Nama lengkap" error={errors.name}><input className="a-input" value={v.name} onChange={(e) => set({ name: e.target.value })} /></Field>
        <Field label="Instansi / perusahaan" error={errors.company}><input className="a-input" value={v.company} onChange={(e) => set({ company: e.target.value })} /></Field>
        <Field label="No. HP" error={errors.phone}><input className="a-input" value={v.phone} inputMode="tel" onChange={(e) => set({ phone: e.target.value })} /></Field>
        <Field label="Email" error={errors.email}><input className="a-input" type="email" value={v.email} onChange={(e) => set({ email: e.target.value })} /></Field>
      </div>
    </Drawer>
  );
}
