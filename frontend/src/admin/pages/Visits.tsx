import { useEffect, useMemo, useRef, useState } from "react";
import { AlertTriangle, Clock, Laptop, LogIn, LogOut, RotateCcw, Search, ShieldX, X } from "lucide-react";
import * as api from "../../api/admin";
import { ApiError } from "../../api/client";
import { errorMessage } from "../../api/errors";
import type { AttendanceRow, VisitDetail } from "../../api/types";
import { useAuth } from "../AdminApp";
import { VisitorMedia } from "../VisitorMedia";
import { useLoad } from "../useLoad";
import { DateCell, EntityCell, NumberCell, StatusCell, TextCell } from "../cells";
import { companyName, personName } from "../format";
import { Button, Card, Field, fmtDuration, fmtRange, fmtTime, Modal, PageHeader, Table, Tabs, useToast } from "../ui";

type ListTab = "expected" | "inside" | "left";
interface Row { id: number; ticket: string; name: string; company: string | null; checkIn?: string; checkOut?: string | null; start?: string; end?: string }
const key = (s: string | null) => (s ?? "").toLowerCase().replace(/[^a-z0-9]/g, ""); // "k7q2-9xma" finds K7Q29XMA
const today = () => new Date().toLocaleDateString("sv-SE"); // the desk PC runs in WIB, like the server's business day

export function Visits() {
  const toast = useToast();
  const [code, setCode] = useState("");
  const [found, setFound] = useState<VisitDetail | "notfound" | null>(null);
  const [tab, setTab] = useState<ListTab>("expected");
  const input = useRef<HTMLInputElement>(null);
  const expected = useLoad(() => api.visits({ status: "APPROVED", date: today(), limit: 200 }), [], true);
  const inside = useLoad(() => api.attendance("inside"), [], true);
  const left = useLoad(() => api.attendance("left_today"), [], true);
  const reload = () => { expected.reload(); inside.reload(); left.reload(); };

  const lookup = async (raw: string) => {
    if (!raw.trim()) return;
    try {
      setFound(await api.visitByTicket(raw));
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) setFound("notfound");
      else {
        setFound(null);
        toast(errorMessage(e), "err"); // never a silent Enter: the officer must know the lookup failed
      }
    }
  };
  const clear = () => {
    setFound(null);
    setCode("");
    reload();
    input.current?.focus();
  };

  const lists = useMemo((): Record<ListTab, Row[]> => {
    const insideIds = new Set((inside.data ?? []).map((a) => a.visit_id));
    // One row per visit: the newest check-out (the list comes newest first), and none for a visitor back inside.
    const leftOnce = new Map<number, AttendanceRow>();
    for (const a of left.data ?? []) if (!insideIds.has(a.visit_id) && !leftOnce.has(a.visit_id)) leftOnce.set(a.visit_id, a);
    const seen = new Set([...insideIds, ...leftOnce.keys()]);
    return {
      expected: (expected.data?.items ?? []).filter((v) => !seen.has(v.id)).map((v) => ({
        id: v.id, ticket: v.ticket_code, name: v.visitor.name, company: v.company?.name ?? null, start: v.start_date, end: v.end_date,
      })),
      inside: (inside.data ?? []).map((a) => ({ id: a.id, ticket: a.ticket_code, name: a.visitor_name, company: a.company, checkIn: a.checked_in_at })),
      left: [...leftOnce.values()].map((a) => ({
        id: a.id, ticket: a.ticket_code, name: a.visitor_name, company: a.company, checkIn: a.checked_in_at, checkOut: a.checked_out_at,
      })),
    };
  }, [expected.data, inside.data, left.data]);
  // One box: typing filters the lists by ticket, name or company.
  const term = key(code);
  const shown = (list: Row[]) => (term ? list.filter((x) => [x.ticket, x.name, x.company].some((v) => key(v).includes(term))) : list);
  // Enter: a single matching row opens; otherwise the text is a ticket code (a scanner types it and presses Enter).
  const hits = term ? [...shown(lists.expected), ...shown(lists.inside), ...shown(lists.left)] : [];
  // Several matches are already listed below; none means it may be a ticket from another day.
  const submit = () => (hits.length === 1 ? lookup(hits[0].ticket) : hits.length === 0 && lookup(code));
  const tabHits: Record<ListTab, number> = { expected: shown(lists.expected).length, inside: shown(lists.inside).length, left: shown(lists.left).length };
  useEffect(() => {
    // Searching jumps to a tab that has results, so a match is never hidden behind another tab.
    if (term && !tabHits[tab]) {
      const next = (Object.keys(tabHits) as ListTab[]).find((t) => tabHits[t]);
      if (next) setTab(next);
    }
  }, [term, tabHits.expected, tabHits.inside, tabHits.left]);
  const rows = shown(lists[tab]);

  return (
    <>
      <PageHeader
        title="Kunjungan Hari Ini"
        sub={new Date().toLocaleDateString("id-ID", { weekday: "long", day: "numeric", month: "long", year: "numeric" })}
      />
      <div className="a-security">
        <Card>
          <form className="a-scan-form" role="search" onSubmit={(e) => { e.preventDefault(); submit(); }}>
            <div className="a-scan-input text">
              <Search size={16} />
              <input id="ticket" ref={input} autoFocus autoComplete="off" spellCheck={false} aria-label="Cari kunjungan"
                placeholder="Cari tiket, nama, atau instansi" value={code} onChange={(e) => { setCode(e.target.value); setFound(null); }} />
              {code && <button type="button" className="a-icon-btn" aria-label="Hapus" onClick={clear}><X size={16} /></button>}
            </div>
            <span className="a-hint">Tekan Enter untuk membuka kunjungan.</span>
          </form>
          {found === "notfound" && (
            <div className="a-result bad">
              <ShieldX size={28} />
              <div><b>Tidak ditemukan</b><span>Periksa kembali kode tiket atau ejaan nama/instansi.</span></div>
            </div>
          )}
          {found && found !== "notfound" && <VisitModal key={found.id} r={found} onClose={() => setFound(null)} onDone={clear} />}
          {(expected.error || inside.error || left.error) && (
            <p className="a-error block" role="alert">{expected.error || inside.error || left.error}</p>
          )}
          <div className="a-stats-inline">
            <div><b>{lists.expected.length}</b><span>Belum check-in</span></div>
            <div><b>{lists.inside.length}</b><span>Check-in</span></div>
            <div><b>{lists.left.length}</b><span>Check-out</span></div>
          </div>
        </Card>

        <Card pad={false}>
          <div className="a-toolbar">
            <Tabs<ListTab> value={tab} onChange={setTab} items={[
              { id: "expected", label: "Belum check-in", count: tabHits.expected },
              { id: "inside", label: "Check-in", count: tabHits.inside },
              { id: "left", label: "Check-out", count: tabHits.left },
            ]} />
          </div>
          <Table
            rows={rows}
            id="visits-today"
            pageSize={8}
            onRowClick={(x) => lookup(x.ticket)}
            empty={term ? "Tidak ada yang cocok dengan pencarian" : tab === "inside" ? "Tidak ada tamu di dalam gedung" : "Tidak ada data"}
            columns={[
              { key: "t", header: "Tiket", width: 120, render: (x) => <TextCell value={x.ticket} mono /> },
              { key: "v", header: "Pengunjung", render: (x) => <EntityCell name={x.name} sub={x.company} subKind="company" /> },
              ...(tab === "expected"
                ? [{ key: "d", header: "Berlaku", align: "right" as const, render: (x: Row) => <DateCell value={x.start} to={x.end} /> }]
                : [
                    { key: "i", header: "Masuk", align: "right" as const, render: (x: Row) => {
                      // a guest still inside from an earlier day: full date, warning colour
                      const old = new Date(x.checkIn!).toLocaleDateString("sv-SE") !== today();
                      return <DateCell value={x.checkIn} mode={old ? "datetime" : "time"} attention={old && tab === "inside" ? "Masuk pada hari sebelumnya, belum check-out" : undefined} />;
                    } },
                    tab === "inside"
                      ? { key: "o", header: "Durasi", align: "right" as const, render: (x: Row) => <NumberCell value={fmtDuration(x.checkIn!, null)} /> }
                      : { key: "o", header: "Keluar", align: "right" as const, render: (x: Row) => <DateCell value={x.checkOut} mode="time" /> },
                  ]),
            ]}
          />
        </Card>
      </div>
    </>
  );
}

/** One visit at the desk: who it is, whether they may enter, and the one action that applies. */
function VisitModal({ r, onClose, onDone }: { r: VisitDetail; onClose: () => void; onDone: () => void }) {
  const { can } = useAuth();
  const toast = useToast();
  const { data: escorts, error: escortsError } = useLoad(() => api.masters("escort-staff"));
  const open = r.attendance.find((a) => a.id === r.open_attendance_id) ?? null;
  const todays = r.attendance.filter((a) => new Date(a.checked_in_at).toLocaleDateString("sv-SE") === today());
  const [staffId, setStaffId] = useState(r.escort ? String(r.escort.id) : "");
  const [staffErr, setStaffErr] = useState(false);
  const [busy, setBusy] = useState(false);
  const validToday = r.start_date <= today() && today() <= r.end_date;
  const canApproveHere = r.status === "PENDING" && can("visit.approve") && can("visit.checkin");

  const blocked =
    r.status === "PENDING" && !canApproveHere ? { icon: <Clock size={22} />, title: "Belum disetujui", text: "Kunjungan masih menunggu persetujuan Seksi PERKASA." }
    : r.status === "REJECTED" ? { icon: <ShieldX size={22} />, title: "Kunjungan ditolak", text: r.reject_reason ?? "" }
    : !open && !validToday ? { icon: <AlertTriangle size={22} />, title: "Tidak berlaku hari ini", text: `Berlaku ${fmtRange(r.start_date, r.end_date)}.` }
    : null;
  const mayCheckIn = !blocked && !open && can("visit.checkin");
  // Left earlier today and back again: the same visit, another entry (shown as "Masuk ke-" in Laporan).
  const lastOut = !open ? todays.filter((a) => a.checked_out_at).at(-1) : undefined;
  const reentry = mayCheckIn && Boolean(lastOut);

  const run = async (fn: () => Promise<VisitDetail>, msg: string) => {
    if (busy) return; // one click, one request
    setBusy(true);
    try {
      await fn();
      toast(msg);
      onDone();
    } catch (e) {
      toast(errorMessage(e), "err");
      setBusy(false);
    }
  };
  const checkIn = () => {
    if (!staffId) return setStaffErr(true);
    run(() => (canApproveHere ? api.approveCheckIn(r.id, Number(staffId)) : api.checkIn(r.id, Number(staffId))),
      `${personName(r.visitor.name)} ${reentry ? "check-in ulang" : "check-in"} ${fmtTime(new Date().toISOString())}`);
  };

  return (
    <Modal open wide onClose={onClose} title={`Tiket ${r.ticket_code}`}
      sub={<><StatusCell status={r.status} /><span aria-hidden>·</span><span>Berlaku {fmtRange(r.start_date, r.end_date)}</span></>}
      footer={<>
        <Button onClick={onClose}>Tutup</Button>
        {open && can("visit.checkout") && (
          <Button kind="navy" icon={<LogOut size={18} />} disabled={busy}
            onClick={() => run(() => api.checkOut(open.id), `${personName(r.visitor.name)} check-out · ${fmtDuration(open.checked_in_at, new Date().toISOString())}`)}>
            Check-out
          </Button>
        )}
        {mayCheckIn && (
          <Button kind="primary" icon={<LogIn size={18} />} disabled={busy} onClick={checkIn}>
            {canApproveHere ? "Setujui & Check-in" : reentry ? "Check-in ulang" : "Check-in"}
          </Button>
        )}
      </>}>
      <div className="a-visit-person">
        <h3>{personName(r.visitor.name)}</h3>
        <p>{r.company ? companyName(r.company.name) : "Tanpa instansi"}<span aria-hidden> · </span><span className="mono">{r.visitor.id_type_name} {r.visitor.id_number_masked}</span></p>
      </div>

      {blocked ? (
        <div className="a-visit-note warn" role="status">{blocked.icon}<div><b>{blocked.title}</b><span>{blocked.text}</span></div></div>
      ) : open ? (
        <div className="a-visit-note info" role="status">
          <LogIn size={22} />
          <div><b>Di dalam gedung sejak {fmtTime(open.checked_in_at)}</b><span>{fmtDuration(open.checked_in_at, null)} · pendamping {open.escort ? personName(open.escort.name) : "—"}</span></div>
        </div>
      ) : reentry && lastOut ? (
        <div className="a-visit-note info" role="status">
          <RotateCcw size={22} />
          <div><b>Sudah check-out pukul {fmtTime(lastOut.checked_out_at!)}</b><span>Masuk kembali dengan tiket yang sama: check-in ulang dicatat sebagai masuk ke-{todays.length + 1} hari ini.</span></div>
        </div>
      ) : null}
      {r.devices.length > 0 && (
        <div className="a-visit-note device"><Laptop size={22} /><div><b>Periksa perangkat</b><span>{r.devices.map((d) => `${d.type} ${d.brand}`).join(", ")}</span></div></div>
      )}

      <VisitorMedia visitorId={r.visitor.id} visitId={r.id} name={personName(r.visitor.name)} />

      <dl className="a-visit-facts">
        <div><dt>Keperluan</dt><dd>{r.purpose?.name ?? "—"}</dd></div>
        <div><dt>Lantai tujuan</dt><dd>{r.floor?.name ?? "—"}</dd></div>
        {r.escort_person && <div><dt>Staf pendamping</dt><dd>{personName(r.escort_person.name)}</dd></div>}
        {r.seksi_pkl && <div><dt>Seksi PERKASA</dt><dd>{r.seksi_pkl.name}</dd></div>}
        {r.details && <div className="full"><dt>Detail</dt><dd>{r.details}</dd></div>}
        {todays.length > 0 && (
          <div className="full"><dt>Hari ini</dt><dd>
            {todays.map((a) => `Masuk ${fmtTime(a.checked_in_at)}${a.checked_out_at ? ` · keluar ${fmtTime(a.checked_out_at)}` : ""}`).join("; ")}
          </dd></div>
        )}
      </dl>

      {mayCheckIn && (
        <Field label="Pendamping (Seksi PERKASA)" error={staffErr ? "Pilih pendamping." : escortsError ?? undefined}>
          <select className="a-input" value={staffId} onChange={(e) => { setStaffId(e.target.value); setStaffErr(false); }}>
            <option value="">Pilih staf…</option>
            {escorts?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        </Field>
      )}
    </Modal>
  );
}
