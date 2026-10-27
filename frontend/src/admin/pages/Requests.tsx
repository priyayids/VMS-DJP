import { useMemo, useState } from "react";
import { useSearchParams } from "react-router";
import { Check, Eye, EyeOff, FileText, IdCard, Laptop, X } from "lucide-react";
import { actions, maskId, masterLabel, useDb, type RequestStatus, type VisitRequest } from "../../prototype/store";
import { useAuth } from "../AdminApp";
import {
  Avatar, Badge, Button, Card, Drawer, Field, fmtAgo, fmtDateTime, fmtRange, KV, Modal, PageHeader, SearchInput, StatusBadge, Table, Tabs, useToast,
} from "../ui";

type Tab = RequestStatus | "ALL";

export function Requests() {
  const db = useDb();
  const [params, setParams] = useSearchParams();
  const [tab, setTab] = useState<Tab>("NEW");
  const [q, setQ] = useState("");
  const openId = params.get("id");

  const visitorOf = (r: VisitRequest) => db.visitors.find((v) => v.id === r.visitorId)!;
  const counts = useMemo(() => {
    const c = { NEW: 0, APPROVED: 0, REJECTED: 0, ALL: db.requests.length };
    db.requests.forEach((r) => c[r.status]++);
    return c;
  }, [db.requests]);

  const rows = useMemo(() => {
    const s = q.trim().toLowerCase();
    return db.requests
      .filter((r) => tab === "ALL" || r.status === tab)
      .filter((r) => {
        if (!s) return true;
        const v = visitorOf(r);
        return [r.ticket, v.name, r.company].some((x) => x.toLowerCase().includes(s));
      })
      // Queue: oldest pending first so nothing waits forever; other tabs newest first.
      .sort((a, b) => (tab === "NEW" ? a.createdAt.localeCompare(b.createdAt) : b.createdAt.localeCompare(a.createdAt)));
  }, [db, tab, q]);

  const open = (id: string | null) => setParams(id ? { id } : {}, { replace: true });

  return (
    <>
      <PageHeader title="Persetujuan Kunjungan" sub="Tinjau pendaftaran dari kiosk sebelum pengunjung dapat check-in." />
      <Card pad={false}>
        <div className="a-toolbar">
          <Tabs<Tab>
            value={tab}
            onChange={setTab}
            items={[
              { id: "NEW", label: "Menunggu", count: counts.NEW },
              { id: "APPROVED", label: "Disetujui", count: counts.APPROVED },
              { id: "REJECTED", label: "Ditolak", count: counts.REJECTED },
              { id: "ALL", label: "Semua", count: counts.ALL },
            ]}
          />
          <SearchInput value={q} onChange={setQ} placeholder="Cari tiket, nama, instansi…" />
        </div>
        <Table
          rows={rows}
          selectedId={openId}
          onRowClick={(r) => open(r.id)}
          empty={tab === "NEW" ? "Tidak ada pendaftaran yang menunggu. 🎉" : "Tidak ada data"}
          columns={[
            { key: "t", header: "Tiket", width: 130, render: (r) => <code className="a-ticket">{r.ticket}</code> },
            {
              key: "v", header: "Pengunjung", render: (r) => {
                const v = visitorOf(r);
                return (
                  <div className="a-person">
                    <Avatar name={v.name} photo={v.photo} size={36} />
                    <div><b>{v.name}</b><span>{r.company}</span></div>
                  </div>
                );
              },
            },
            { key: "p", header: "Keperluan", render: (r) => masterLabel(db.masters.purposes, r.purposeId) },
            {
              key: "f", header: "Lantai", render: (r) => (
                <span className="a-row tight">
                  {masterLabel(db.masters.floors, r.floorId)}
                  {r.devices && <span title="Membawa perangkat" className="a-ico-flag"><Laptop size={15} /></span>}
                </span>
              ),
            },
            { key: "d", header: "Tanggal kunjungan", render: (r) => fmtRange(r.startDate, r.endDate) },
            { key: "s", header: "Status", width: 130, render: (r) => <StatusBadge status={r.status} /> },
            { key: "c", header: "Didaftarkan", width: 130, render: (r) => <span className="a-muted">{fmtAgo(r.createdAt)}</span> },
          ]}
        />
      </Card>
      {/* keyed so "Tampilkan NIK" and the reject draft never carry over to another request */}
      <RequestDrawer key={openId} id={openId} onClose={() => open(null)} />
    </>
  );
}

export function RequestDrawer({ id, onClose }: { id: string | null; onClose: () => void }) {
  const db = useDb();
  const { user } = useAuth();
  const toast = useToast();
  const [revealId, setRevealId] = useState(false);
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  const [reasonErr, setReasonErr] = useState("");

  const r = db.requests.find((x) => x.id === id);
  if (!r) return null;
  const v = db.visitors.find((x) => x.id === r.visitorId)!;
  const history = db.requests.filter((x) => x.visitorId === v.id && x.id !== r.id).length;
  const staffName = masterLabel(db.masters.staff, r.staffId);

  const approve = () => {
    actions.decide(r.id, true, user.name);
    toast(`Kunjungan ${r.ticket} disetujui`);
    onClose();
  };
  const reject = () => {
    if (reason.trim().length < 5) return setReasonErr("Tuliskan alasan (min. 5 karakter) agar pengunjung dapat diberi penjelasan.");
    actions.decide(r.id, false, user.name, reason.trim());
    toast(`Kunjungan ${r.ticket} ditolak`, "err");
    setRejecting(false);
    setReason("");
    onClose();
  };

  return (
    <>
      <Drawer
        open
        wide
        onClose={onClose}
        title={<span className="a-row tight">Tiket <code className="a-ticket lg">{r.ticket}</code></span>}
        sub={<span className="a-row tight"><StatusBadge status={r.status} /> <span className="a-muted">didaftarkan {fmtDateTime(r.createdAt)}</span></span>}
        footer={
          r.status === "NEW" ? (
            <>
              <Button kind="danger" icon={<X size={18} />} onClick={() => setRejecting(true)}>Tolak</Button>
              <Button kind="primary" icon={<Check size={18} />} onClick={approve}>Setujui kunjungan</Button>
            </>
          ) : (
            <Button onClick={onClose}>Tutup</Button>
          )
        }
      >
        <div className="a-visitor-head">
          <Avatar name={v.name} photo={v.photo} size={96} />
          <div>
            <h3>{v.name}</h3>
            <p>{r.company}</p>
            <div className="a-row tight">
              <Badge tone="blue">{v.idType === "PASPOR" ? "Paspor" : v.idType}</Badge>
              <code className="a-mono">{revealId ? v.idNumber : maskId(v.idNumber)}</code>
              <button className="a-link" onClick={() => setRevealId(!revealId)}>
                {revealId ? <><EyeOff size={14} /> Sembunyikan</> : <><Eye size={14} /> Tampilkan</>}
              </button>
            </div>
            {history > 0 && <span className="a-muted small">{history} kunjungan sebelumnya</span>}
          </div>
        </div>

        {r.status !== "NEW" && (
          <div className={`a-decision ${r.status === "APPROVED" ? "ok" : "no"}`}>
            {r.status === "APPROVED" ? "Disetujui" : "Ditolak"} oleh <b>{r.decidedBy}</b> · {r.decidedAt && fmtDateTime(r.decidedAt)}
            {r.rejectReason && <p>Alasan: {r.rejectReason}</p>}
          </div>
        )}

        <div className="a-grid2">
          <Card title="Kunjungan">
            <KV k="Keperluan">{masterLabel(db.masters.purposes, r.purposeId)}</KV>
            <KV k="Lantai">{masterLabel(db.masters.floors, r.floorId)}</KV>
            <KV k="Tanggal">{fmtRange(r.startDate, r.endDate)}</KV>
            <KV k="Detail">{r.details}</KV>
            <KV k="No. dokumen">{r.docNumber}</KV>
          </Card>
          <Card title="Kontak">
            <KV k="No. HP">{v.phone}</KV>
            <KV k="Email">{v.email}</KV>
          </Card>
        </div>

        <Card title={<span className="a-row tight"><IdCard size={18} /> Kartu identitas</span>}>
          <div className="a-idcard-ph">
            <IdCard size={40} strokeWidth={1.3} />
            <span>Gambar hasil pindai ditampilkan di sini (akses tercatat di log)</span>
          </div>
        </Card>

        {r.devices && (
          <Card
            title={<span className="a-row tight"><Laptop size={18} /> Perangkat ke Data Center</span>}
            actions={<Button small icon={<FileText size={16} />} onClick={() => toast("Prototipe: PDF formulir dibuat oleh backend")}>Formulir PDF</Button>}
          >
            <table className="a-mini-table">
              <thead><tr><th>#</th><th>Jenis</th><th>Merk</th><th>Keperluan</th></tr></thead>
              <tbody>
                {r.devices.map((d, i) => <tr key={i}><td>{i + 1}</td><td>{d.type}</td><td>{d.brand}</td><td>{d.purpose}</td></tr>)}
              </tbody>
            </table>
            <div className="a-grid2 compact">
              <KV k="Staf pendamping">{staffName}</KV>
              <KV k="Seksi PKL">{r.seksiPkl}</KV>
            </div>
          </Card>
        )}
      </Drawer>

      <Modal
        open={rejecting}
        onClose={() => setRejecting(false)}
        title={`Tolak kunjungan ${r.ticket}?`}
        footer={
          <>
            <Button onClick={() => setRejecting(false)}>Batal</Button>
            <Button kind="danger" onClick={reject}>Tolak kunjungan</Button>
          </>
        }
      >
        <Field label="Alasan penolakan" error={reasonErr} hint="Akan tercatat di log dan terlihat oleh petugas lain.">
          <textarea className="a-input area" rows={3} autoFocus value={reason} onChange={(e) => { setReason(e.target.value); setReasonErr(""); }} />
        </Field>
      </Modal>
    </>
  );
}
