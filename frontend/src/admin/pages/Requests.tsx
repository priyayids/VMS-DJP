import { useEffect, useState } from "react";
import { useSearchParams } from "react-router";
import { Check, Columns3, FileText, Laptop, LogIn, X } from "lucide-react";
import * as api from "../../api/admin";
import { errorMessage } from "../../api/errors";
import type { Presence, Status, VisitDetail, VisitRow } from "../../api/types";
import { useAuth } from "../AdminApp";
import { openPdf } from "../blob";
import { useLoad } from "../useLoad";
import { VisitorMedia } from "../VisitorMedia";
import { DateCell, EmptyCell, EntityCell, NumberCell, PresenceCell, StatusCell, TextCell } from "../cells";
import { companyName, personName } from "../format";
import { Button, Card, type Column, Field, fmtDateTime, fmtRange, Modal, PageHeader, SearchInput, Table, usePaging, Tabs, useToast } from "../ui";

type Tab = Status | "ALL";
const TABS: { id: Tab; label: string }[] = [
  { id: "PENDING", label: "Menunggu" }, { id: "APPROVED", label: "Disetujui" }, { id: "REJECTED", label: "Ditolak" }, { id: "ALL", label: "Semua" },
];
// Hidden unless picked under "Kolom", so the table fits a 1440 px screen; the ticket is in the detail and searchable.
const OPTIONAL = [{ key: "t", header: "Tiket" }, { key: "c", header: "Didaftarkan" }];
const COLS_KEY = "vms.requests.columns";
const savedCols = (): string[] => {
  try { return JSON.parse(localStorage.getItem(COLS_KEY) ?? "[]"); } catch { return []; }
};

export function Requests() {
  const [params, setParams] = useSearchParams();
  const toast = useToast();
  const [tab, setTab] = useState<Tab>("PENDING");
  const [q, setQ] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [presenceFilter, setPresenceFilter] = useState<Presence | "">(""); // only on the Disetujui tab
  const openId = params.get("id") ? Number(params.get("id")) : null;
  const presence = tab === "APPROVED" && presenceFilter ? presenceFilter : undefined;
  const pg = usePaging("requests", 10, [tab, q, from, to, presence]);
  const { data, error, reload } = useLoad(
    () => api.visits({ status: tab === "ALL" ? undefined : tab, q, date_from: from, date_to: to, presence, limit: pg.limit, offset: pg.offset }),
    [tab, q, from, to, presence, pg.limit, pg.offset], true,
  );
  // Tab counts follow the date range, so each count matches what its tab shows before searching.
  const { data: counts, reload: recount } = useLoad(async () => {
    const totals = await Promise.all(TABS.map((t) => api.visits({ status: t.id === "ALL" ? undefined : t.id, date_from: from, date_to: to, limit: 1 })));
    return Object.fromEntries(TABS.map((t, i) => [t.id, totals[i].total])) as Record<Tab, number>;
  }, [from, to], true);
  const open = (id: number | null) => setParams(id ? { id: String(id) } : {}, { replace: true });
  const [cols, setCols] = useState(savedCols);
  const toggleCol = (key: string) => {
    const next = cols.includes(key) ? cols.filter((k) => k !== key) : [...cols, key];
    setCols(next);
    localStorage.setItem(COLS_KEY, JSON.stringify(next));
  };
  const shown = (key: string) => !OPTIONAL.some((c) => c.key === key) || cols.includes(key);

  return (
    <>
      <PageHeader title="Persetujuan Kunjungan" sub="Tinjau dan setujui permohonan kunjungan." />
      <Card pad={false}>
        <div className="a-toolbar">
          <Tabs<Tab> value={tab} onChange={setTab} items={TABS.map((t) => ({ ...t, count: counts?.[t.id] }))} />
          {/* here, not beside search: the filter row is full on Disetujui and would wrap */}
          <details className="a-cols">
            <summary className="a-btn ghost small"><Columns3 size={16} /> Kolom{cols.length ? ` (+${cols.length})` : ""}</summary>
            <div className="a-cols-menu">
              {OPTIONAL.map((c) => (
                <label key={c.key}><input type="checkbox" checked={cols.includes(c.key)} onChange={() => toggleCol(c.key)} /> {c.header}</label>
              ))}
            </div>
          </details>
        </div>
        <div className="a-toolbar">
          <div className="a-toolbar-actions">
            {tab === "APPROVED" && (
              <select className="a-input sm" value={presenceFilter} onChange={(e) => setPresenceFilter(e.target.value as Presence | "")} aria-label="Filter kehadiran">
                <option value="">Semua kehadiran</option>
                <option value="NONE">Belum check-in</option>
                <option value="IN">Sudah check-in (masih di dalam)</option>
                <option value="OUT">Sudah check-out</option>
              </select>
            )}
            <input className="a-input sm" type="date" value={from} max={to || undefined} onChange={(e) => setFrom(e.target.value)} aria-label="Tanggal kunjungan dari" title="Tanggal kunjungan dari" />
            <span className="a-muted small">s/d</span>
            <input className="a-input sm" type="date" value={to} min={from || undefined} onChange={(e) => setTo(e.target.value)} aria-label="Tanggal kunjungan sampai" title="Tanggal kunjungan sampai" />
          </div>
          <SearchInput value={q} onChange={setQ} placeholder="Cari tiket, nama, instansi…" />
        </div>
        {error && <p className="a-error block">{error}</p>}
        <Table
          rows={data?.items ?? []}
          paging={pg}
          total={data?.total ?? 0}
          selectedId={openId}
          onRowClick={(r) => open(r.id)}
          empty={tab === "PENDING" ? "Tidak ada pendaftaran yang menunggu." : "Tidak ada data"}
          columns={([
            { key: "t", header: "Tiket", width: 110, render: (r) => <TextCell value={r.ticket_code} mono /> },
            { key: "v", header: "Pengunjung", render: (r) => <EntityCell name={r.visitor.name} sub={r.company?.name} subKind="company" /> },
            { key: "p", header: "Keperluan", render: (r) => <TextCell value={r.purpose?.name} wrap /> },
            { key: "f", header: "Lantai", render: (r) => <TextCell value={r.floor?.name} wrap /> },
            { key: "dv", header: "Perangkat", render: (r) => (r.device_count ? (
              <Button small icon={<FileText size={14} />} title={`${r.device_count} perangkat — buka formulir PDF`}
                aria-label={`${r.device_count} perangkat, formulir ${r.ticket_code} (PDF)`}
                onClick={(e) => { e.stopPropagation(); openPdf(api.deviceFormPath(r.id)).catch((err) => toast(errorMessage(err), "err")); }}>
                {r.device_count} · PDF
              </Button>
            ) : <EmptyCell />) },
            { key: "d", header: "Tanggal kunjungan", align: "right", render: (r) => <DateCell value={r.start_date} to={r.end_date} /> },
            // On Disetujui every status is the same, so that column shows whether the visitor has checked in instead.
            tab === "APPROVED"
              ? { key: "k", header: "Kehadiran", width: 140, render: (r: VisitRow) => <PresenceCell presence={r.presence} /> }
              : { key: "s", header: "Status", width: 130, render: (r: VisitRow) => <StatusCell status={r.status} /> },
            { key: "c", header: "Didaftarkan", width: 130, align: "right", render: (r) => <DateCell value={r.created_at} mode="relative" /> },
          ] satisfies Column<VisitRow>[]).filter((c) => shown(c.key))}
        />
      </Card>
      {/* keyed so a revealed NIK or a reject draft never carries over to another request */}
      {openId && <RequestModal key={openId} id={openId} onClose={() => open(null)} onChanged={() => { reload(); recount(); }} />}
    </>
  );
}

export function RequestModal({ id, onClose, onChanged }: { id: number; onClose: () => void; onChanged: () => void }) {
  const { can } = useAuth();
  const toast = useToast();
  const { data: r, error } = useLoad(() => api.visit(id), [id]);
  const { data: person } = useLoad(async () => (r ? api.visitorDetail(r.visitor.id) : null), [r?.visitor.id]);
  const { data: escorts } = useLoad(() => api.masters("escort-staff"));
  const [nik, setNik] = useState<string | null>(null);
  // Full ID number as soon as the detail opens (owner's ruling); each load is still logged as VIEW_ID.
  useEffect(() => {
    if (r?.visitor.id == null) return;
    let alive = true;
    api.revealIdNumber(r?.visitor.id).then((x) => alive && setNik(x.id_number), (e) => alive && toast(errorMessage(e), "err"));
    return () => { alive = false; };
  }, [r?.visitor.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const [rejecting, setRejecting] = useState(false);
  const [checkingIn, setCheckingIn] = useState(false);
  const [escort, setEscort] = useState("");
  const [reason, setReason] = useState("");
  const [formErr, setFormErr] = useState("");
  const [busy, setBusy] = useState(false);

  if (error) return <Modal open wide onClose={onClose} title="Kunjungan" footer={<Button onClick={onClose}>Tutup</Button>}><p className="a-error block">{error}</p></Modal>;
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
    if (!escort) return setFormErr("Pilih pendamping.");
    act(() => api.approveCheckIn(r.id, Number(escort)), `${personName(r.visitor.name)} disetujui & check-in`);
  };

  return (
    <>
      <Modal
        open wide onClose={onClose}
        title={`Tiket ${r.ticket_code}`}
        sub={<><StatusCell status={r.status} /><span aria-hidden>·</span><span>didaftarkan {fmtDateTime(r.created_at)}</span></>}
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
        <div className="a-visit-person">
          <div className="a-row tight wrap">
            <h3>{personName(r.visitor.name)}</h3>
            {person?.needs_review && <StatusCell status="NEEDS_REVIEW" />}
          </div>
          <p>
            {r.company ? companyName(r.company.name) : "Tanpa instansi"}<span aria-hidden> · </span>
            <span className="mono">{r.visitor.id_type_name} {nik ?? r.visitor.id_number_masked}</span>
          </p>
          {person && person.visit_count > 1 && <p className="small">{person.visit_count - 1} kunjungan sebelumnya</p>}
        </div>

        {r.status !== "PENDING" && r.decided_by && (
          <div className={`a-visit-note ${r.status === "APPROVED" ? "ok" : "warn"}`} role="status">
            {r.status === "APPROVED" ? <Check size={22} /> : <X size={22} />}
            <div>
              <b>{r.status === "APPROVED" ? "Disetujui" : "Ditolak"} oleh {personName(r.decided_by.name)}</b>
              <span>{r.decided_at && fmtDateTime(r.decided_at)}{r.reject_reason && ` · Alasan: ${r.reject_reason}`}</span>
            </div>
          </div>
        )}

        <VisitorMedia visitorId={r.visitor.id} visitId={r.id} name={personName(r.visitor.name)} />

        <dl className="a-visit-facts">
          <div><dt>Keperluan</dt><dd>{r.purpose?.name ?? "—"}</dd></div>
          <div><dt>Lantai tujuan</dt><dd>{r.floor?.name ?? "—"}</dd></div>
          <div><dt>Tanggal kunjungan</dt><dd>{fmtRange(r.start_date, r.end_date)}</dd></div>
          <div><dt>Cara input</dt><dd>{r.entry_mode === "MANUAL" ? (r.card_captured ? "Diketik manual (foto kartu)" : "Diketik manual (foto kartu dari kunjungan sebelumnya)") : r.entry_mode === "CAMERA" ? "Foto kamera" : r.entry_mode === "SCAN" ? "Pemindai" : r.entry_mode === "STAFF" ? `Didaftarkan oleh ${r.registered_by?.name ?? "pegawai"}` : r.entry_mode === "API" ? `Sistem lain: ${r.api_key?.name ?? "API"}` : r.entry_mode === "BUILDING" ? "Kartu Visitor gedung" : "—"}</dd></div>
          <div><dt>No. HP</dt><dd>{person?.phone || "—"}</dd></div>
          <div><dt>Email</dt><dd>{person?.email || "—"}</dd></div>
          <div><dt>No. dokumen</dt><dd>{r.document_number || "—"}</dd></div>
          {r.details && <div className="full"><dt>Detail</dt><dd>{r.details}</dd></div>}
        </dl>

        {r.devices.length > 0 && (
          <section className="a-visit-block">
            <header>
              <span className="a-row tight"><Laptop size={16} /> Perangkat ke Data Center</span>
              <Button small icon={<FileText size={16} />} onClick={() => openPdf(api.deviceFormPath(r.id)).catch((e) => toast(errorMessage(e), "err"))}>Formulir PDF</Button>
            </header>
            <table className="a-mini-table">
              <thead><tr><th>#</th><th>Jenis</th><th>Merk</th><th>Keperluan</th></tr></thead>
              <tbody>{r.devices.map((d, i) => <tr key={i}><td><NumberCell value={i + 1} /></td><td><TextCell value={d.type} /></td><td><TextCell value={d.brand} /></td><td><TextCell value={d.purpose} /></td></tr>)}</tbody>
            </table>
            <dl className="a-visit-facts plain">
              <div><dt>Staf pendamping</dt><dd>{(r.escort_person ?? r.escort) ? personName((r.escort_person ?? r.escort)!.name) : "—"}</dd></div>
              <div><dt>Seksi PERKASA</dt><dd>{r.seksi_pkl?.name ?? "—"}</dd></div>
            </dl>
          </section>
        )}
      </Modal>

      <Modal open={rejecting} onClose={() => setRejecting(false)} title={`Tolak kunjungan ${r.ticket_code}?`}
        footer={<><Button onClick={() => setRejecting(false)}>Batal</Button><Button kind="danger" disabled={busy} onClick={reject}>Tolak kunjungan</Button></>}>
        <Field label="Alasan penolakan" error={formErr} hint="Akan tercatat di log dan terlihat oleh petugas lain.">
          <textarea className="a-input area" rows={3} autoFocus value={reason} onChange={(e) => { setReason(e.target.value); setFormErr(""); }} />
        </Field>
      </Modal>

      <Modal open={checkingIn} onClose={() => setCheckingIn(false)} title={`Setujui & check-in ${personName(r.visitor.name)}?`}
        footer={<><Button onClick={() => setCheckingIn(false)}>Batal</Button><Button kind="primary" disabled={busy} onClick={approveCheckIn}>Setujui &amp; Check-in</Button></>}>
        <Field label="Pendamping (Seksi PERKASA)" error={formErr}>
          <select className="a-input" value={escort} autoFocus onChange={(e) => { setEscort(e.target.value); setFormErr(""); }}>
            <option value="">Pilih…</option>
            {escorts?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        </Field>
      </Modal>
    </>
  );
}
