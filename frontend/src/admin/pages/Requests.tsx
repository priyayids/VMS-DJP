import { useState } from "react";
import { useSearchParams } from "react-router";
import { Check, Eye, FileText, IdCard, Laptop, LogIn, X } from "lucide-react";
import * as api from "../../api/admin";
import { errorMessage } from "../../api/errors";
import type { Status, VisitDetail } from "../../api/types";
import { useAuth } from "../AdminApp";
import { openPdf, useBlobUrl } from "../blob";
import { useLoad } from "../useLoad";
import { DateCell, EntityCell, NumberCell, StatusCell, TextCell } from "../cells";
import { companyName, personName } from "../format";
import { idLabel } from "../labels";
import { Button, Card, Drawer, FacePhoto, Field, fmtDateTime, fmtRange, KV, Modal, PageHeader, SearchInput, Table, Tabs, useToast } from "../ui";

type Tab = Status | "ALL";
const TABS: { id: Tab; label: string }[] = [
  { id: "PENDING", label: "Menunggu" }, { id: "APPROVED", label: "Disetujui" }, { id: "REJECTED", label: "Ditolak" }, { id: "ALL", label: "Semua" },
];

export function Requests() {
  const [params, setParams] = useSearchParams();
  const [tab, setTab] = useState<Tab>("PENDING");
  const [q, setQ] = useState("");
  const openId = params.get("id") ? Number(params.get("id")) : null;
  // shortcut: lists show the first 200 matches (search narrows them); add server paging if one tab outgrows that
  const { data, error, reload } = useLoad(() => api.visits({ status: tab === "ALL" ? undefined : tab, q, limit: 200 }), [tab, q], true);
  const { data: counts, reload: recount } = useLoad(async () => {
    const totals = await Promise.all(TABS.map((t) => api.visits({ status: t.id === "ALL" ? undefined : t.id, limit: 1 })));
    return Object.fromEntries(TABS.map((t, i) => [t.id, totals[i].total])) as Record<Tab, number>;
  }, [], true);
  const open = (id: number | null) => setParams(id ? { id: String(id) } : {}, { replace: true });

  return (
    <>
      <PageHeader title="Persetujuan Kunjungan" sub="Tinjau pendaftaran dari kiosk sebelum pengunjung dapat check-in." />
      <Card pad={false}>
        <div className="a-toolbar">
          <Tabs<Tab> value={tab} onChange={setTab} items={TABS.map((t) => ({ ...t, count: counts?.[t.id] }))} />
          <SearchInput value={q} onChange={setQ} placeholder="Cari tiket, nama, instansi…" />
        </div>
        {error && <p className="a-error block">{error}</p>}
        <Table
          rows={data?.items ?? []}
          selectedId={openId}
          onRowClick={(r) => open(r.id)}
          empty={tab === "PENDING" ? "Tidak ada pendaftaran yang menunggu. 🎉" : "Tidak ada data"}
          columns={[
            { key: "t", header: "Tiket", width: 130, render: (r) => <TextCell value={r.ticket_code} mono /> },
            { key: "v", header: "Pengunjung", render: (r) => <EntityCell name={r.visitor.name} sub={r.company?.name} subKind="company" /> },
            { key: "p", header: "Keperluan", render: (r) => <TextCell value={r.purpose?.name} /> },
            { key: "f", header: "Lantai", render: (r) => <TextCell value={r.floor?.name} /> },
            { key: "d", header: "Tanggal kunjungan", align: "right", render: (r) => <DateCell value={r.start_date} to={r.end_date} /> },
            { key: "s", header: "Status", width: 130, render: (r) => <StatusCell status={r.status} /> },
            { key: "c", header: "Didaftarkan", width: 130, align: "right", render: (r) => <DateCell value={r.created_at} mode="relative" /> },
          ]}
        />
      </Card>
      {/* keyed so a revealed NIK or a reject draft never carries over to another request */}
      {openId && <RequestDrawer key={openId} id={openId} onClose={() => open(null)} onChanged={() => { reload(); recount(); }} />}
    </>
  );
}

export function RequestDrawer({ id, onClose, onChanged }: { id: number; onClose: () => void; onChanged: () => void }) {
  const { can } = useAuth();
  const toast = useToast();
  const { data: r, error } = useLoad(() => api.visit(id), [id]);
  const { data: person } = useLoad(async () => (r ? api.visitorDetail(r.visitor.id) : null), [r?.visitor.id]);
  const { data: docs } = useLoad(async () => (r ? api.documents(r.visitor.id) : []), [r?.visitor.id]);
  const { data: escorts } = useLoad(() => api.masters("escort-staff"));
  const [nik, setNik] = useState<string | null>(null);
  const [showCard, setShowCard] = useState(false);
  const [rejecting, setRejecting] = useState(false);
  const [checkingIn, setCheckingIn] = useState(false);
  const [escort, setEscort] = useState("");
  const [reason, setReason] = useState("");
  const [formErr, setFormErr] = useState("");
  const [busy, setBusy] = useState(false);

  const face = docs?.find((d) => d.kind === "FACE_PHOTO" && d.visit_request_id === id) ?? docs?.find((d) => d.kind === "FACE_PHOTO");
  const card = docs?.find((d) => d.kind === "ID_CARD" && d.visit_request_id === id) ?? docs?.find((d) => d.kind === "ID_CARD");
  const faceUrl = useBlobUrl(face ? api.documentPath(face.id) : null);
  const cardUrl = useBlobUrl(card && showCard ? api.documentPath(card.id) : null); // loading it is the audited view

  if (error) return <Drawer open onClose={onClose} title="Kunjungan"><p className="a-error block">{error}</p></Drawer>;
  if (!r) return null;

  const act = async (fn: () => Promise<VisitDetail>, msg: string, tone?: "err") => {
    if (busy) return;
    setBusy(true);
    try {
      await fn();
      toast(msg, tone);
      onChanged();
      onClose();
    } catch (e) {
      toast(errorMessage(e), "err");
      setBusy(false);
    }
  };
  const reject = () => {
    if (reason.trim().length < 5) return setFormErr("Tuliskan alasan (min. 5 karakter) agar pengunjung dapat diberi penjelasan.");
    act(() => api.reject(r.id, reason.trim()), `Kunjungan ${r.ticket_code} ditolak`, "err");
  };
  const approveCheckIn = () => {
    if (!escort) return setFormErr("Pilih staf pendamping.");
    act(() => api.approveCheckIn(r.id, Number(escort)), `${personName(r.visitor.name)} disetujui & check-in`);
  };
  const reveal = async () => {
    try {
      setNik((await api.revealIdNumber(r.visitor.id)).id_number);
    } catch (e) {
      toast(errorMessage(e), "err");
    }
  };

  return (
    <>
      <Drawer
        open wide onClose={onClose}
        title={<span className="a-row tight">Tiket <code className="a-ticket lg">{r.ticket_code}</code></span>}
        sub={<span className="a-row tight"><StatusCell status={r.status} /> <span className="a-muted">didaftarkan {fmtDateTime(r.created_at)}</span></span>}
        footer={
          r.status === "PENDING" && can("visit.approve") ? (
            <>
              <Button kind="danger" icon={<X size={18} />} disabled={busy} onClick={() => { setFormErr(""); setRejecting(true); }}>Tolak</Button>
              <Button icon={<Check size={18} />} disabled={busy} onClick={() => act(() => api.approve(r.id), `Kunjungan ${r.ticket_code} disetujui`)}>Setujui</Button>
              {can("visit.checkin") && (
                <Button kind="primary" icon={<LogIn size={18} />} disabled={busy} onClick={() => { setFormErr(""); setEscort(r.escort ? String(r.escort.id) : ""); setCheckingIn(true); }}>
                  Setujui &amp; Check-in
                </Button>
              )}
            </>
          ) : <Button onClick={onClose}>Tutup</Button>
        }
      >
        <div className="a-visitor-head">
          <FacePhoto name={personName(r.visitor.name)} photo={faceUrl} size={96} />
          <div>
            <h3>{personName(r.visitor.name)}</h3>
            <p>{r.company ? companyName(r.company.name) : "—"}</p>
            <div className="a-row tight">
              <span>{idLabel(r.visitor.id_type)}</span>
              <code className="a-mono">{nik ?? r.visitor.id_number_masked}</code>
              {can("visitor.view_id") && !nik && (
                <button className="a-link" onClick={reveal} title="Akses tercatat di log"><Eye size={14} /> Tampilkan</button>
              )}
            </div>
            {person && person.visit_count > 1 && <span className="a-muted small">{person.visit_count - 1} kunjungan sebelumnya</span>}
            {person?.needs_review && <StatusCell status="NEEDS_REVIEW" />}
          </div>
        </div>

        {r.status !== "PENDING" && r.decided_by && (
          <div className={`a-decision ${r.status === "APPROVED" ? "ok" : "no"}`}>
            {r.status === "APPROVED" ? "Disetujui" : "Ditolak"} oleh <b>{personName(r.decided_by.name)}</b> · {r.decided_at && fmtDateTime(r.decided_at)}
            {r.reject_reason && <p>Alasan: {r.reject_reason}</p>}
          </div>
        )}

        <div className="a-grid2">
          <Card title="Kunjungan">
            <KV k="Keperluan">{r.purpose?.name}</KV>
            <KV k="Lantai">{r.floor?.name}</KV>
            <KV k="Tanggal">{fmtRange(r.start_date, r.end_date)}</KV>
            <KV k="Detail">{r.details}</KV>
            <KV k="No. dokumen">{r.document_number}</KV>
            <KV k="Cara input">{r.entry_mode === "MANUAL" ? "Diketik manual (foto kartu)" : r.entry_mode === "CAMERA" ? "Foto kamera" : r.entry_mode === "SCAN" ? "Pemindai" : null}</KV>
          </Card>
          <Card title="Kontak">
            <KV k="No. HP">{person?.phone}</KV>
            <KV k="Email">{person?.email}</KV>
          </Card>
        </div>

        <Card title={<span className="a-row tight"><IdCard size={18} /> Kartu identitas</span>}>
          {!card ? <p className="a-muted">Tidak ada gambar kartu.</p>
            : !can("visitor.view_id") ? <p className="a-muted">Anda tidak memiliki izin melihat kartu identitas.</p>
            : cardUrl ? <img className="a-idcard-img" src={cardUrl} alt="Kartu identitas" />
            : (
              <div className="a-idcard-ph">
                <IdCard size={40} strokeWidth={1.3} />
                <Button small icon={<Eye size={16} />} onClick={() => setShowCard(true)}>Lihat kartu identitas</Button>
                <span>Setiap akses tercatat di log aktivitas.</span>
              </div>
            )}
        </Card>

        {r.devices.length > 0 && (
          <Card
            title={<span className="a-row tight"><Laptop size={18} /> Perangkat ke Data Center</span>}
            actions={<Button small icon={<FileText size={16} />} onClick={() => openPdf(api.deviceFormPath(r.id)).catch((e) => toast(errorMessage(e), "err"))}>Formulir PDF</Button>}
          >
            <table className="a-mini-table">
              <thead><tr><th>#</th><th>Jenis</th><th>Merk</th><th>Keperluan</th></tr></thead>
              <tbody>{r.devices.map((d, i) => <tr key={i}><td><NumberCell value={i + 1} /></td><td><TextCell value={d.type} /></td><td><TextCell value={d.brand} /></td><td><TextCell value={d.purpose} /></td></tr>)}</tbody>
            </table>
            <div className="a-grid2 compact">
              <KV k="Staf pendamping">{r.escort && personName(r.escort.name)}</KV>
              <KV k="Seksi PKL">{r.seksi_pkl?.name}</KV>
            </div>
          </Card>
        )}
      </Drawer>

      <Modal open={rejecting} onClose={() => setRejecting(false)} title={`Tolak kunjungan ${r.ticket_code}?`}
        footer={<><Button onClick={() => setRejecting(false)}>Batal</Button><Button kind="danger" disabled={busy} onClick={reject}>Tolak kunjungan</Button></>}>
        <Field label="Alasan penolakan" error={formErr} hint="Akan tercatat di log dan terlihat oleh petugas lain.">
          <textarea className="a-input area" rows={3} autoFocus value={reason} onChange={(e) => { setReason(e.target.value); setFormErr(""); }} />
        </Field>
      </Modal>

      <Modal open={checkingIn} onClose={() => setCheckingIn(false)} title={`Setujui & check-in ${personName(r.visitor.name)}?`}
        footer={<><Button onClick={() => setCheckingIn(false)}>Batal</Button><Button kind="primary" disabled={busy} onClick={approveCheckIn}>Setujui &amp; Check-in</Button></>}>
        <Field label="Staf pendamping" error={formErr}>
          <select className="a-input" value={escort} autoFocus onChange={(e) => { setEscort(e.target.value); setFormErr(""); }}>
            <option value="">Pilih…</option>
            {escorts?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        </Field>
      </Modal>
    </>
  );
}
