import { useEffect, useState } from "react";
import { AlertTriangle, FileText, Pencil } from "lucide-react";
import * as api from "../../api/admin";
import { errorMessage } from "../../api/errors";
import type { VisitorOut } from "../../api/types";
import { DateCell, EmptyCell, EntityCell, NumberCell, StatusCell, TextCell } from "../cells";
import { companyName, personName } from "../format";
import { useAuth } from "../AdminApp";
import { VisitorMedia } from "../VisitorMedia";
import { useLoad } from "../useLoad";
import { RequestModal } from "./Requests";
import { Button, Card, Drawer, Field, fmtRange, Modal, PageHeader, SearchInput, Table, usePaging, useToast } from "../ui";

export function Visitors() {
  const [q, setQ] = useState("");
  const [openId, setOpenId] = useState<number | null>(null);
  const [editing, setEditing] = useState<VisitorOut | null>(null);
  const pg = usePaging("visitors", 10, [q]);
  const { data, error, reload } = useLoad(() => api.visitors({ q, limit: pg.limit, offset: pg.offset }), [q, pg.limit, pg.offset]);

  return (
    <>
      <PageHeader title="Pengunjung" sub="Data pengunjung dan riwayat kunjungannya." />
      <Card pad={false}>
        <div className="a-toolbar">
          <span className="a-muted">{data ? `${data.total.toLocaleString("id-ID")} pengunjung` : ""}</span>
          <SearchInput value={q} onChange={setQ} placeholder="Cari nama, instansi, atau nomor identitas lengkap…" />
        </div>
        {error && <p className="a-error block">{error}</p>}
        <Table
          rows={data?.items ?? []}
          paging={pg}
          total={data?.total ?? 0}
          onRowClick={(v) => setOpenId(v.id)}
          selectedId={openId}
          columns={[
            { key: "n", header: "Nama", render: (v) => <EntityCell name={v.name} sub={v.email} /> },
            { key: "i", header: "Identitas", render: (v) => <TextCell value={`${v.id_type_name} ${v.id_number_masked}`} mono /> },
            { key: "r", header: "Tinjauan", width: 140, render: (v) => (v.needs_review ? <StatusCell status="NEEDS_REVIEW" /> : <EmptyCell />) },
            { key: "c", header: "Instansi", render: (v) => <TextCell value={v.company?.name} kind="company" /> },
            { key: "p", header: "No. HP", render: (v) => <TextCell value={v.phone} /> },
            { key: "k", header: "Kunjungan", align: "right", width: 110, render: (v) => <NumberCell value={v.visit_count} /> },
            { key: "l", header: "Terakhir", align: "right", width: 140, render: (v) => <DateCell value={v.last_visit_at} mode="date" /> },
          ]}
        />
      </Card>
      {openId && <VisitorModal key={openId} id={openId} onClose={() => setOpenId(null)} onEdit={(v) => { setOpenId(null); setEditing(v); }} />}
      {editing && <VisitorForm key={editing.id} initial={editing} onClose={() => setEditing(null)} onSaved={reload} />}
    </>
  );
}

function VisitorModal({ id, onClose, onEdit }: { id: number; onClose: () => void; onEdit: (v: VisitorOut) => void }) {
  const { can } = useAuth();
  const toast = useToast();
  const { data: v, reload } = useLoad(() => api.visitorDetail(id), [id]);
  const [nik, setNik] = useState<string | null>(null);
  // Full ID number as soon as the detail opens (owner's ruling); each load is still logged as VIEW_ID.
  useEffect(() => {
    if (id == null) return;
    let alive = true;
    api.revealIdNumber(id).then((x) => alive && setNik(x.id_number), (e) => alive && toast(errorMessage(e), "err"));
    return () => { alive = false; };
  }, [id]); // eslint-disable-line react-hooks/exhaustive-deps
  const [visitId, setVisitId] = useState<number | null>(null); // a history row opened on top, as in Persetujuan
  if (!v) return null;


  return (
    <>
      <Modal open wide onClose={onClose} title={personName(v.name)}
        sub={<>{v.needs_review ? <StatusCell status="NEEDS_REVIEW" /> : null}<span>{v.company ? companyName(v.company.name) : "Tanpa instansi"}</span></>}
        footer={<>
          <Button onClick={onClose}>Tutup</Button>
          {can("visitor.edit") && <Button kind="navy" icon={<Pencil size={16} />} onClick={() => onEdit(v)}>Ubah data</Button>}
        </>}>
        {v.review && (
          <div className="a-visit-note warn" role="note">
            <AlertTriangle size={22} />
            <div>
              <b>Perlu ditinjau: {v.review.field === "name" ? "nama" : `nomor ${v.id_type_name}`}</b>
              <span>
                {v.review.problem}
                {v.review.expected && <> Format yang benar: <strong>{v.review.expected}</strong>.</>}{" "}
                {v.review.field === "name"
                  ? "Perbaiki lewat Ubah data. Tanda ini hilang setelah data disimpan."
                  : "Cocokkan dengan kartu asli pengunjung, lalu isi nomor yang benar lewat Ubah data → Ganti nomor identitas. Tanda ini hilang setelah nomor yang sesuai format disimpan."}
              </span>
            </div>
          </div>
        )}

        <VisitorMedia visitorId={v.id} name={personName(v.name)} />

        <dl className="a-visit-facts">
          <div>
            <dt>{v.id_type_name}</dt>
            <dd className="a-row tight wrap">
              <code className="a-mono">{nik ?? v.id_number_masked}</code>
            </dd>
          </div>
          <div><dt>Jumlah kunjungan</dt><dd>{v.visit_count.toLocaleString("id-ID")}</dd></div>
          <div><dt>No. HP</dt><dd>{v.phone || "—"}</dd></div>
          <div><dt>Email</dt><dd>{v.email || "—"}</dd></div>
        </dl>

        <section className="a-visit-block">
          <header><span>Riwayat pendaftaran</span></header>
          {v.visits.length === 0 ? <p className="a-empty-sm">Belum ada pendaftaran.</p> : (
            <ul className="a-list">
              {v.visits.map((r) => (
                <li key={r.id} className="static">
                  <code className="a-ticket">{r.ticket_code}</code>
                  <div><b>{fmtRange(r.start_date, r.end_date)}</b></div>
                  <StatusCell status={r.status} />
                  <Button small icon={<FileText size={14} />} aria-label={`Detail kunjungan ${r.ticket_code}`} onClick={() => setVisitId(r.id)}>Detail</Button>
                </li>
              ))}
            </ul>
          )}
        </section>
      </Modal>
      {visitId && <RequestModal key={visitId} id={visitId} onClose={() => setVisitId(null)} onChanged={reload} />}
    </>
  );
}

function VisitorForm({ initial, onClose, onSaved }: { initial: VisitorOut; onClose: () => void; onSaved: () => void }) {
  const toast = useToast();
  const [f, setF] = useState({ name: initial.name, phone: initial.phone ?? "", email: initial.email ?? "", company: initial.company?.name ?? "" });
  const [changeId, setChangeId] = useState(initial.review?.field === "id_number"); // a bad number is the thing to fix
  const { data: types } = useLoad(api.idTypes);
  const [idType, setIdType] = useState(initial.id_type_id);
  const rule = types?.find((t) => t.id === idType);
  const [idNumber, setIdNumber] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (p: Partial<typeof f>) => setF({ ...f, ...p });

  const save = async () => {
    if (busy) return;
    setBusy(true);
    try {
      await api.editVisitor(initial.id, {
        name: f.name.trim().toUpperCase(), phone: f.phone, email: f.email, company_name: f.company,
        ...(changeId ? { id_type_id: idType, id_number: idNumber } : {}),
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
        {initial.review && <div className="a-review" role="note"><b>Yang perlu diperbaiki</b><p>{initial.review.problem}</p></div>}
        <Field label="Nama lengkap"><input className="a-input" value={f.name} onChange={(e) => set({ name: e.target.value })} /></Field>
        <Field label="Instansi / perusahaan"><input className="a-input" value={f.company} onChange={(e) => set({ company: e.target.value })} /></Field>
        <Field label="No. HP"><input className="a-input" value={f.phone} inputMode="tel" onChange={(e) => set({ phone: e.target.value })} /></Field>
        <Field label="Email"><input className="a-input" type="email" value={f.email} onChange={(e) => set({ email: e.target.value })} /></Field>
        {changeId ? (
          <>
            <Field label="Jenis identitas">
              <select className="a-input" value={idType} onChange={(e) => setIdType(Number(e.target.value))}>
                {types?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
              </select>
            </Field>
            <Field label="Nomor identitas baru" hint={rule ? `Format: ${rule.format}` : undefined}><input className="a-input a-mono" value={idNumber} onChange={(e) => setIdNumber(e.target.value)} /></Field>
          </>
        ) : (
          <button className="a-link" onClick={() => setChangeId(true)}>Ganti nomor identitas</button>
        )}
      </div>
    </Drawer>
  );
}
