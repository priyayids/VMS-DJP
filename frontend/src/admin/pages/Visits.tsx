import { useMemo, useRef, useState } from "react";
import { AlertTriangle, Clock, Laptop, LogIn, LogOut, Search, ShieldX, X } from "lucide-react";
import * as api from "../../api/admin";
import { ApiError } from "../../api/client";
import { errorMessage } from "../../api/errors";
import type { VisitDetail } from "../../api/types";
import { useAuth } from "../AdminApp";
import { useBlobUrl } from "../blob";
import { useLoad } from "../useLoad";
import { DateCell, EntityCell, NumberCell, StatusCell, TextCell } from "../cells";
import { companyName, personName } from "../format";
import { idLabel } from "../labels";
import { Button, Card, FacePhoto, fmtDuration, fmtRange, fmtTime, KV, PageHeader, Table, Tabs, useToast } from "../ui";

type ListTab = "expected" | "inside" | "left";
interface Row { id: number; ticket: string; name: string; company: string | null; checkIn?: string; checkOut?: string | null; start?: string; end?: string }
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
      const v = await api.visitByTicket(raw);
      setFound(v);
      setCode(v.ticket_code);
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
    const seen = new Set([...(inside.data ?? []), ...(left.data ?? [])].map((a) => a.visit_id));
    return {
      expected: (expected.data?.items ?? []).filter((v) => !seen.has(v.id)).map((v) => ({
        id: v.id, ticket: v.ticket_code, name: v.visitor.name, company: v.company?.name ?? null, start: v.start_date, end: v.end_date,
      })),
      inside: (inside.data ?? []).map((a) => ({ id: a.id, ticket: a.ticket_code, name: a.visitor_name, company: a.company, checkIn: a.checked_in_at })),
      left: (left.data ?? []).map((a) => ({
        id: a.id, ticket: a.ticket_code, name: a.visitor_name, company: a.company, checkIn: a.checked_in_at, checkOut: a.checked_out_at,
      })),
    };
  }, [expected.data, inside.data, left.data]);
  const rows = lists[tab];

  return (
    <>
      <PageHeader
        title="Kunjungan Hari Ini"
        sub={new Date().toLocaleDateString("id-ID", { weekday: "long", day: "numeric", month: "long", year: "numeric" })}
      />
      <div className="a-security">
        <Card>
          <form className="a-scan-form" onSubmit={(e) => { e.preventDefault(); lookup(code); }}>
            <label htmlFor="ticket" className="a-label">Nomor tiket</label>
            <div className="a-row">
              <div className="a-scan-input">
                <Search size={16} />
                <input id="ticket" ref={input} autoFocus autoComplete="off" spellCheck={false} placeholder="mis. K7Q2-9XMA"
                  value={code} onChange={(e) => { setCode(e.target.value); setFound(null); }} />
                {code && <button type="button" className="a-icon-btn" aria-label="Hapus" onClick={clear}><X size={16} /></button>}
              </div>
              <Button kind="navy" type="submit">Cari</Button>
            </div>
          </form>
          {found === "notfound" && (
            <div className="a-result bad">
              <ShieldX size={28} />
              <div><b>Tiket tidak ditemukan</b><span>Periksa kembali kode pada layar/foto pengunjung.</span></div>
            </div>
          )}
          {found && found !== "notfound" && <ResultPanel key={found.id} r={found} onDone={clear} />}
          {(expected.error || inside.error || left.error) && (
            <p className="a-error block" role="alert">{expected.error || inside.error || left.error}</p>
          )}
          {!found && (
            <div className="a-stats-inline">
              <div><b>{lists.expected.length}</b><span>Belum datang</span></div>
              <div><b>{lists.inside.length}</b><span>Di dalam</span></div>
              <div><b>{lists.left.length}</b><span>Sudah keluar</span></div>
            </div>
          )}
        </Card>

        <Card pad={false}>
          <div className="a-toolbar">
            <Tabs<ListTab> value={tab} onChange={setTab} items={[
              { id: "expected", label: "Belum datang", count: lists.expected.length },
              { id: "inside", label: "Di dalam", count: lists.inside.length },
              { id: "left", label: "Sudah keluar", count: lists.left.length },
            ]} />
          </div>
          <Table
            rows={rows}
            pageSize={8}
            onRowClick={(x) => { lookup(x.ticket); window.scrollTo({ top: 0, behavior: "smooth" }); }}
            empty={tab === "inside" ? "Tidak ada tamu di dalam gedung" : "Tidak ada data"}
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

function ResultPanel({ r, onDone }: { r: VisitDetail; onDone: () => void }) {
  const { can } = useAuth();
  const toast = useToast();
  const { data: escorts, error: escortsError } = useLoad(() => api.masters("escort-staff"));
  const { data: docs } = useLoad(() => api.documents(r.visitor.id)); // the face to compare with the person at the desk
  const face = docs?.find((d) => d.kind === "FACE_PHOTO" && d.visit_request_id === r.id) ?? docs?.find((d) => d.kind === "FACE_PHOTO");
  const faceUrl = useBlobUrl(face ? api.documentPath(face.id) : null);
  const open = r.attendance.find((a) => a.id === r.open_attendance_id) ?? null;
  const visitsToday = r.attendance.filter((a) => new Date(a.checked_in_at).toLocaleDateString("sv-SE") === today()).length;
  const [staffId, setStaffId] = useState(r.escort ? String(r.escort.id) : "");
  const [staffErr, setStaffErr] = useState(false);
  const [busy, setBusy] = useState(false);
  const validToday = r.start_date <= today() && today() <= r.end_date;
  const canApproveHere = r.status === "PENDING" && can("visit.approve") && can("visit.checkin");

  const blocked =
    r.status === "PENDING" && !canApproveHere ? { icon: <Clock size={28} />, title: "Belum disetujui", text: "Kunjungan masih menunggu persetujuan Seksi PKL." }
    : r.status === "REJECTED" ? { icon: <ShieldX size={28} />, title: "Kunjungan ditolak", text: r.reject_reason ?? "" }
    : !open && !validToday ? { icon: <AlertTriangle size={28} />, title: "Tidak berlaku hari ini", text: `Berlaku ${fmtRange(r.start_date, r.end_date)}.` }
    : null;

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
      `${personName(r.visitor.name)} check-in ${fmtTime(new Date().toISOString())}`);
  };

  return (
    <div className={`a-result ${blocked ? "warn" : open ? "inside" : "ok"}`}>
      <div className="a-result-main">
        <FacePhoto name={personName(r.visitor.name)} photo={faceUrl} size={88} />
        <div className="a-result-info">
          <div className="a-row tight"><h3>{personName(r.visitor.name)}</h3><StatusCell status={r.status} /></div>
          <p>{r.company ? companyName(r.company.name) : "—"}</p>
          <div className="a-grid2 compact">
            <KV k="Identitas">{idLabel(r.visitor.id_type)} · {r.visitor.id_number_masked}</KV>
            <KV k="Keperluan">{r.purpose?.name}</KV>
            <KV k="Tujuan">{r.floor?.name}</KV>
            <KV k="Berlaku">{fmtRange(r.start_date, r.end_date)}</KV>
          </div>
          {r.devices.length > 0 && (
            <div className="a-devices-flag">
              <Laptop size={18} /> Periksa perangkat: {r.devices.map((d) => `${d.type} ${d.brand}`).join(", ")}
            </div>
          )}
        </div>
      </div>

      {blocked ? (
        <div className="a-result-block">
          {blocked.icon}
          <div><b>{blocked.title}</b><span>{blocked.text}</span></div>
        </div>
      ) : open ? (
        <div className="a-result-actions">
          <span className="a-muted">Di dalam sejak <b>{fmtTime(open.checked_in_at)}</b> ({fmtDuration(open.checked_in_at, null)}) · pendamping {open.escort ? personName(open.escort.name) : "—"}</span>
          {can("visit.checkout") && (
            <Button kind="navy" icon={<LogOut size={18} />} disabled={busy}
              onClick={() => run(() => api.checkOut(open.id), `${personName(r.visitor.name)} check-out · ${fmtDuration(open.checked_in_at, new Date().toISOString())}`)}>
              Check-out
            </Button>
          )}
        </div>
      ) : can("visit.checkin") ? (
        <div className="a-result-actions">
          <label className={`a-field inline${staffErr ? " invalid" : ""}`}>
            <span className="a-label">Staf pendamping</span>
            <select className="a-input" value={staffId} onChange={(e) => { setStaffId(e.target.value); setStaffErr(false); }}>
              <option value="">Pilih staf…</option>
              {escorts?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </label>
          {escortsError && <span className="a-error">{escortsError}</span>}
          {visitsToday > 0 && <span className="a-muted small">Masuk ke-{visitsToday + 1} hari ini</span>}
          <Button kind="primary" icon={<LogIn size={18} />} disabled={busy} onClick={checkIn}>
            {canApproveHere ? "Setujui & Check-in" : "Check-in"}
          </Button>
        </div>
      ) : null}
    </div>
  );
}
