import { useEffect, useMemo, useRef, useState } from "react";
import jsQR from "jsqr";
import { AlertTriangle, Camera, Clock, Laptop, LogIn, LogOut, QrCode, ScanLine, ShieldX, X } from "lucide-react";
import * as api from "../../api/admin";
import { ApiError } from "../../api/client";
import { errorMessage } from "../../api/errors";
import type { VisitDetail } from "../../api/types";
import { useAuth } from "../AdminApp";
import { useLoad } from "../useLoad";
import { Avatar, Badge, Button, Card, fmtDuration, fmtRange, fmtTime, KV, Modal, PageHeader, StatusBadge, Table, Tabs, useToast } from "../ui";

type ListTab = "expected" | "inside" | "left";
interface Row { id: number; ticket: string; name: string; company: string | null; checkIn?: string; checkOut?: string | null; range?: string }
const today = () => new Date().toLocaleDateString("sv-SE"); // the desk PC runs in WIB, like the server's business day

export function Visits() {
  const toast = useToast();
  const [code, setCode] = useState("");
  const [found, setFound] = useState<VisitDetail | "notfound" | null>(null);
  const [scanning, setScanning] = useState(false);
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
        id: v.id, ticket: v.ticket_code, name: v.visitor.name, company: v.company?.name ?? null, range: fmtRange(v.start_date, v.end_date),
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
        <Card className="a-scan-card">
          <form className="a-scan-form" onSubmit={(e) => { e.preventDefault(); lookup(code); }}>
            <label htmlFor="ticket" className="a-scan-label"><QrCode size={22} /> Pindai QR atau ketik nomor tiket</label>
            <div className="a-row">
              <div className="a-scan-input">
                <ScanLine size={24} />
                {/* Handheld USB scanners type the code + Enter, so this field doubles as the scanner target. */}
                <input id="ticket" ref={input} autoFocus autoComplete="off" spellCheck={false} placeholder="mis. K7Q2-9XMA"
                  value={code} onChange={(e) => { setCode(e.target.value); setFound(null); }} />
                {code && <button type="button" className="a-icon-btn" aria-label="Hapus" onClick={clear}><X size={18} /></button>}
              </div>
              <Button kind="navy" type="submit">Cari</Button>
              <Button icon={<Camera size={18} />} onClick={() => setScanning(true)}>Kamera</Button>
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
              { key: "t", header: "Tiket", width: 120, render: (x) => <code className="a-ticket">{x.ticket}</code> },
              { key: "v", header: "Pengunjung", render: (x) => (
                <div className="a-person"><Avatar name={x.name} size={32} /><div><b>{x.name}</b><span>{x.company ?? "–"}</span></div></div>
              ) },
              ...(tab === "expected"
                ? [{ key: "d", header: "Berlaku", render: (x: Row) => x.range }]
                : [
                    { key: "i", header: "Masuk", render: (x: Row) => {
                      const old = new Date(x.checkIn!).toLocaleDateString("sv-SE") !== today();
                      return <span className="a-row tight">{fmtTime(x.checkIn!)}{old && <Badge tone="red">sejak {new Date(x.checkIn!).toLocaleDateString("id-ID", { day: "numeric", month: "short" })}</Badge>}</span>;
                    } },
                    { key: "o", header: tab === "inside" ? "Durasi" : "Keluar", render: (x: Row) =>
                      tab === "inside" ? fmtDuration(x.checkIn!, null) : fmtTime(x.checkOut!) },
                  ]),
            ]}
          />
        </Card>
      </div>
      {scanning && <QrScanner onClose={() => setScanning(false)} onCode={(c) => { setScanning(false); lookup(c); }} />}
    </>
  );
}

function ResultPanel({ r, onDone }: { r: VisitDetail; onDone: () => void }) {
  const { can } = useAuth();
  const toast = useToast();
  const { data: escorts, error: escortsError } = useLoad(() => api.masters("escort-staff"));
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
      `${r.visitor.name} check-in ${fmtTime(new Date().toISOString())}`);
  };

  return (
    <div className={`a-result ${blocked ? "warn" : open ? "inside" : "ok"}`}>
      <div className="a-result-main">
        <Avatar name={r.visitor.name} size={88} />
        <div className="a-result-info">
          <div className="a-row tight"><h3>{r.visitor.name}</h3><StatusBadge status={r.status} /></div>
          <p>{r.company?.name ?? "–"}</p>
          <div className="a-grid2 compact">
            <KV k="Identitas">{r.visitor.id_type} · {r.visitor.id_number_masked}</KV>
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
          <span className="a-muted">Di dalam sejak <b>{fmtTime(open.checked_in_at)}</b> ({fmtDuration(open.checked_in_at, null)}) · pendamping {open.escort?.name ?? "–"}</span>
          {can("visit.checkout") && (
            <Button kind="navy" icon={<LogOut size={18} />} disabled={busy}
              onClick={() => run(() => api.checkOut(open.id), `${r.visitor.name} check-out · ${fmtDuration(open.checked_in_at, new Date().toISOString())}`)}>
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

function QrScanner({ onClose, onCode }: { onClose: () => void; onCode: (c: string) => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const [err, setErr] = useState("");
  const onCodeRef = useRef(onCode); // latest callback without restarting the camera on every parent render
  onCodeRef.current = onCode;

  useEffect(() => {
    let stream: MediaStream | null = null;
    let raf = 0;
    let alive = true;
    const canvas = document.createElement("canvas");
    const g = canvas.getContext("2d", { willReadFrequently: true })!;
    const tick = () => {
      const v = video.current;
      if (v && v.readyState >= 2) {
        canvas.width = v.videoWidth;
        canvas.height = v.videoHeight;
        g.drawImage(v, 0, 0);
        const hit = jsQR(g.getImageData(0, 0, canvas.width, canvas.height).data, canvas.width, canvas.height);
        if (hit?.data) return onCodeRef.current(hit.data);
      }
      raf = requestAnimationFrame(tick);
    };
    navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } })
      .then((s) => {
        if (!alive) return s.getTracks().forEach((t) => t.stop());
        stream = s;
        video.current!.srcObject = s;
        raf = requestAnimationFrame(tick);
      })
      .catch(() => setErr("Kamera tidak tersedia. Gunakan pemindai genggam atau ketik nomor tiket."));
    return () => {
      alive = false;
      cancelAnimationFrame(raf);
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, []);

  return (
    <Modal open onClose={onClose} title="Pindai QR tiket" footer={<Button onClick={onClose}>Tutup</Button>}>
      {err ? <p className="a-error block">{err}</p> : (
        <div className="a-qr-view">
          <video ref={video} autoPlay playsInline muted />
          <span className="a-qr-frame" />
        </div>
      )}
    </Modal>
  );
}
