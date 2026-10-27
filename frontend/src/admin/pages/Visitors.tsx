import { useState } from "react";
import { Eye, IdCard, Pencil } from "lucide-react";
import * as api from "../../api/admin";
import { errorMessage } from "../../api/errors";
import type { IdType, VisitorOut } from "../../api/types";
import { useAuth } from "../AdminApp";
import { useBlobUrl } from "../blob";
import { useLoad } from "../useLoad";
import { Avatar, Badge, Button, Card, Drawer, Field, fmtDate, fmtRange, KV, PageHeader, SearchInput, StatusBadge, Table, useToast } from "../ui";

const ID_LABEL: Record<IdType, string> = { KTP: "KTP", SIM: "SIM", NIP: "NIP", PASPOR: "Paspor", LAINNYA: "Lainnya" };

export function Visitors() {
  const [q, setQ] = useState("");
  const [openId, setOpenId] = useState<number | null>(null);
  const [editing, setEditing] = useState<VisitorOut | null>(null);
  // shortcut: shows the 200 most recent matches; search (name, company, exact ID number) narrows it down
  const { data, error, reload } = useLoad(() => api.visitors({ q, limit: 200 }), [q]);

  return (
    <>
      <PageHeader title="Pengunjung" sub="Data orang yang pernah mendaftar. Nomor identitas disamarkan." />
      <Card pad={false}>
        <div className="a-toolbar">
          <span className="a-muted">{data ? `${data.total} pengunjung` : ""}</span>
          <SearchInput value={q} onChange={setQ} placeholder="Cari nama, instansi, atau nomor identitas lengkap…" />
        </div>
        {error && <p className="a-error block">{error}</p>}
        <Table
          rows={data?.items ?? []}
          onRowClick={(v) => setOpenId(v.id)}
          selectedId={openId}
          columns={[
            { key: "n", header: "Nama", render: (v) => <div className="a-person"><Avatar name={v.name} size={36} /><div><b>{v.name}</b><span>{v.email ?? "–"}</span></div></div> },
            { key: "i", header: "Identitas", render: (v) => (
              <span className="a-row tight"><Badge tone="blue">{ID_LABEL[v.id_type]}</Badge><code className="a-mono">{v.id_number_masked}</code>
                {v.needs_review && <Badge tone="yellow">tinjau</Badge>}</span>
            ) },
            { key: "c", header: "Instansi", render: (v) => v.company?.name ?? "–" },
            { key: "p", header: "No. HP", render: (v) => v.phone ?? "–" },
            { key: "k", header: "Kunjungan", align: "right", width: 110, render: (v) => v.visit_count },
            { key: "l", header: "Terakhir", width: 140, render: (v) => (v.last_visit_at ? fmtDate(v.last_visit_at) : "–") },
          ]}
        />
      </Card>
      {openId && <VisitorDrawer key={openId} id={openId} onClose={() => setOpenId(null)} onEdit={(v) => { setOpenId(null); setEditing(v); }} />}
      {editing && <VisitorForm key={editing.id} initial={editing} onClose={() => setEditing(null)} onSaved={reload} />}
    </>
  );
}

function VisitorDrawer({ id, onClose, onEdit }: { id: number; onClose: () => void; onEdit: (v: VisitorOut) => void }) {
  const { can } = useAuth();
  const toast = useToast();
  const { data: v } = useLoad(() => api.visitorDetail(id), [id]);
  const { data: docs } = useLoad(() => api.documents(id), [id]);
  const [nik, setNik] = useState<string | null>(null);
  const [showCard, setShowCard] = useState(false);
  const face = docs?.find((d) => d.kind === "FACE_PHOTO");
  const card = docs?.find((d) => d.kind === "ID_CARD");
  const faceUrl = useBlobUrl(face ? api.documentPath(face.id) : null);
  const cardUrl = useBlobUrl(card && showCard ? api.documentPath(card.id) : null);
  if (!v) return null;

  const reveal = async () => {
    try {
      setNik((await api.revealIdNumber(id)).id_number);
    } catch (e) {
      toast(errorMessage(e), "err");
    }
  };

  return (
    <Drawer open onClose={onClose} title={v.name} sub={v.company?.name}
      footer={can("visitor.edit") ? <Button kind="navy" icon={<Pencil size={16} />} onClick={() => onEdit(v)}>Ubah data</Button> : <Button onClick={onClose}>Tutup</Button>}>
      <div className="a-visitor-head">
        <Avatar name={v.name} photo={faceUrl} size={96} />
        <div className="a-stats-inline compact">
          <div><b>{v.visit_count}</b><span>Pendaftaran</span></div>
        </div>
      </div>
      <Card>
        <KV k={ID_LABEL[v.id_type]}>
          <span className="a-row tight">
            <code className="a-mono">{nik ?? v.id_number_masked}</code>
            {can("visitor.view_id") && !nik && <button className="a-link" onClick={reveal} title="Akses tercatat di log"><Eye size={14} /> Tampilkan</button>}
          </span>
        </KV>
        <KV k="No. HP">{v.phone}</KV>
        <KV k="Email">{v.email}</KV>
        {v.needs_review && <KV k="Catatan">Nomor identitas perlu ditinjau (data lama tidak lengkap/tidak sesuai format)</KV>}
      </Card>
      {card && can("visitor.view_id") && (
        <Card title={<span className="a-row tight"><IdCard size={18} /> Kartu identitas terakhir</span>}>
          {cardUrl ? <img className="a-idcard-img" src={cardUrl} alt="Kartu identitas" />
            : <Button small icon={<Eye size={16} />} onClick={() => setShowCard(true)}>Lihat (tercatat di log)</Button>}
        </Card>
      )}
      <Card title="Riwayat pendaftaran" pad={false}>
        <ul className="a-list">
          {v.visits.map((r) => (
            <li key={r.id} className="static">
              <code className="a-ticket">{r.ticket_code}</code>
              <div><b>{fmtRange(r.start_date, r.end_date)}</b></div>
              <StatusBadge status={r.status} />
            </li>
          ))}
        </ul>
      </Card>
    </Drawer>
  );
}

function VisitorForm({ initial, onClose, onSaved }: { initial: VisitorOut; onClose: () => void; onSaved: () => void }) {
  const toast = useToast();
  const [f, setF] = useState({ name: initial.name, phone: initial.phone ?? "", email: initial.email ?? "", company: initial.company?.name ?? "" });
  const [changeId, setChangeId] = useState(false);
  const [idType, setIdType] = useState<IdType>(initial.id_type);
  const [idNumber, setIdNumber] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (p: Partial<typeof f>) => setF({ ...f, ...p });

  const save = async () => {
    if (busy) return;
    setBusy(true);
    try {
      await api.editVisitor(initial.id, {
        name: f.name.trim().toUpperCase(), phone: f.phone, email: f.email, company_name: f.company,
        ...(changeId ? { id_type: idType, id_number: idNumber } : {}),
      });
      toast("Perubahan disimpan");
      onSaved();
      onClose();
    } catch (e) {
      toast(errorMessage(e), "err");
      setBusy(false);
    }
  };

  return (
    <Drawer open onClose={onClose} title="Ubah data pengunjung"
      footer={<><Button onClick={onClose}>Batal</Button><Button kind="primary" disabled={busy} onClick={save}>Simpan</Button></>}>
      <div className="a-form">
        <Field label="Nama lengkap"><input className="a-input" value={f.name} onChange={(e) => set({ name: e.target.value })} /></Field>
        <Field label="Instansi / perusahaan"><input className="a-input" value={f.company} onChange={(e) => set({ company: e.target.value })} /></Field>
        <Field label="No. HP"><input className="a-input" value={f.phone} inputMode="tel" onChange={(e) => set({ phone: e.target.value })} /></Field>
        <Field label="Email"><input className="a-input" type="email" value={f.email} onChange={(e) => set({ email: e.target.value })} /></Field>
        {changeId ? (
          <>
            <Field label="Jenis identitas">
              <select className="a-input" value={idType} onChange={(e) => setIdType(e.target.value as IdType)}>
                {Object.entries(ID_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
              </select>
            </Field>
            <Field label="Nomor identitas baru"><input className="a-input a-mono" value={idNumber} onChange={(e) => setIdNumber(e.target.value)} /></Field>
          </>
        ) : (
          <button className="a-link" onClick={() => setChangeId(true)}>Ganti nomor identitas</button>
        )}
      </div>
    </Drawer>
  );
}
