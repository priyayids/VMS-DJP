import { useEffect, useMemo, useRef, useState } from "react";
import jsQR from "jsqr";
import { AlertTriangle, Camera, Clock, Laptop, LogIn, LogOut, QrCode, ScanLine, ShieldX, X } from "lucide-react";
import {
  actions, attendanceToday, isValidToday, maskId, masterLabel, openAttendance, today, useDb,
  type Attendance, type Visitor, type VisitRequest,
} from "../../prototype/store";
import { useAuth } from "../AdminApp";
import { Avatar, Badge, Button, Card, fmtDuration, fmtRange, fmtTime, KV, Modal, PageHeader, StatusBadge, Table, Tabs, useToast } from "../ui";

const norm = (s: string) => s.toUpperCase().replace(/[^A-Z0-9]/g, "");
type ListTab = "expected" | "inside" | "left";
interface Row { id: string; r: VisitRequest; v: Visitor; a: Attendance | null }

export function Visits() {
  const db = useDb();
  const [code, setCode] = useState("");
  const [result, setResult] = useState<string | "notfound" | null>(null); // request id
  const [scanning, setScanning] = useState(false);
  const [tab, setTab] = useState<ListTab>("expected");
  const input = useRef<HTMLInputElement>(null);

  const lookup = (raw: string) => {
    const n = norm(raw);
    if (!n) return;
    const r = db.requests.find((x) => norm(x.ticket) === n);
    setResult(r ? r.id : "notfound");
    setCode(r ? r.ticket : raw.toUpperCase());
  };

  const clear = () => {
    setResult(null);
    setCode("");
    input.current?.focus();
  };

  const lists = useMemo((): Record<ListTab, Row[]> => {
    const vis = (r: VisitRequest) => db.visitors.find((v) => v.id === r.visitorId)!;
    const reqById = new Map(db.requests.map((r) => [r.id, r]));
    const expected = db.requests
      .filter((r) => r.status === "APPROVED" && isValidToday(r) && !openAttendance(db, r.id) && attendanceToday(db, r.id).length === 0)
      .map((r) => ({ id: r.id, r, v: vis(r), a: null }));
    const inside = db.attendance
      .filter((a) => !a.checkOutAt)
      .map((a) => ({ id: a.id, a, r: reqById.get(a.requestId)!, v: vis(reqById.get(a.requestId)!) }));
    const left = db.attendance
      .filter((a) => a.checkOutAt && new Date(a.checkOutAt).toLocaleDateString("sv-SE") === today())
      .map((a) => ({ id: a.id, a, r: reqById.get(a.requestId)!, v: vis(reqById.get(a.requestId)!) }));
    return { expected, inside, left };
  }, [db]);

  const rows = lists[tab];

  return (
    <>
      <PageHeader
        title="Kunjungan Hari Ini"
        sub={new Date().toLocaleDateString("id-ID", { weekday: "long", day: "numeric", month: "long", year: "numeric" })}
      />

      <div className="a-security">
        <Card className="a-scan-card">
          <form
            className="a-scan-form"
            onSubmit={(e) => { e.preventDefault(); lookup(code); }}
          >
            <label htmlFor="ticket" className="a-scan-label"><QrCode size={22} /> Pindai QR atau ketik nomor tiket</label>
            <div className="a-row">
              <div className="a-scan-input">
                <ScanLine size={24} />
                {/* Handheld USB scanners type the code + Enter, so this field doubles as the scanner target. */}
                <input id="ticket" ref={input} autoFocus autoComplete="off" spellCheck={false} placeholder="mis. K7Q2-9XMA"
                  value={code} onChange={(e) => { setCode(e.target.value); setResult(null); }} />
                {code && <button type="button" className="a-icon-btn" aria-label="Hapus" onClick={clear}><X size={18} /></button>}
              </div>
              <Button kind="navy" type="submit">Cari</Button>
              <Button icon={<Camera size={18} />} onClick={() => setScanning(true)}>Kamera</Button>
            </div>
          </form>
          {result === "notfound" && (
            <div className="a-result bad">
              <ShieldX size={28} />
              <div><b>Tiket tidak ditemukan</b><span>Periksa kembali kode pada layar/foto pengunjung.</span></div>
            </div>
          )}
          {result && result !== "notfound" && <ResultPanel key={result} id={result} onDone={clear} />}
          {!result && (
            <div className="a-stats-inline">
              <div><b>{lists.expected.length}</b><span>Belum datang</span></div>
              <div><b>{lists.inside.length}</b><span>Di dalam</span></div>
              <div><b>{lists.left.length}</b><span>Sudah keluar</span></div>
            </div>
          )}
        </Card>

        <Card pad={false}>
          <div className="a-toolbar">
            <Tabs<ListTab>
              value={tab}
              onChange={setTab}
              items={[
                { id: "expected", label: "Belum datang", count: lists.expected.length },
                { id: "inside", label: "Di dalam", count: lists.inside.length },
                { id: "left", label: "Sudah keluar", count: lists.left.length },
              ]}
            />
          </div>
          <Table
            rows={rows}
            pageSize={8}
            onRowClick={(x) => { setCode(x.r.ticket); setResult(x.r.id); window.scrollTo({ top: 0, behavior: "smooth" }); }}
            empty={tab === "inside" ? "Tidak ada tamu di dalam gedung" : "Tidak ada data"}
            columns={[
              { key: "t", header: "Tiket", width: 120, render: (x) => <code className="a-ticket">{x.r.ticket}</code> },
              { key: "v", header: "Pengunjung", render: (x) => (
                <div className="a-person"><Avatar name={x.v.name} photo={x.v.photo} size={32} /><div><b>{x.v.name}</b><span>{x.r.company}</span></div></div>
              ) },
              { key: "f", header: "Tujuan", render: (x) => (
                <span className="a-row tight">{masterLabel(db.masters.floors, x.r.floorId)}{x.r.devices && <span className="a-ico-flag" title="Membawa perangkat"><Laptop size={14} /></span>}</span>
              ) },
              ...(tab === "expected"
                ? [{ key: "d", header: "Berlaku", render: (x: Row) => fmtRange(x.r.startDate, x.r.endDate) }]
                : [
                    { key: "i", header: "Masuk", render: (x: Row) => {
                      const a = x.a!;
                      const old = new Date(a.checkInAt).toLocaleDateString("sv-SE") !== today();
                      return <span className="a-row tight">{fmtTime(a.checkInAt)}{old && <Badge tone="red">sejak {new Date(a.checkInAt).toLocaleDateString("id-ID", { day: "numeric", month: "short" })}</Badge>}</span>;
                    } },
                    { key: "o", header: tab === "inside" ? "Durasi" : "Keluar", render: (x: Row) =>
                      tab === "inside" ? fmtDuration(x.a!.checkInAt, null) : fmtTime(x.a!.checkOutAt!) },
                  ]),
            ]}
          />
        </Card>
      </div>

      {scanning && <QrScanner onClose={() => setScanning(false)} onCode={(c) => { setScanning(false); lookup(c); }} />}
    </>
  );
}

function ResultPanel({ id, onDone }: { id: string; onDone: () => void }) {
  const db = useDb();
  const { user } = useAuth();
  const toast = useToast();
  const r = db.requests.find((x) => x.id === id)!;
  const v = db.visitors.find((x) => x.id === r.visitorId)!;
  const open = openAttendance(db, r.id);
  const visitsToday = attendanceToday(db, r.id).length;
  const activeStaff = db.masters.staff.filter((s) => s.active);
  const [staffId, setStaffId] = useState(r.staffId ?? "");
  const [staffErr, setStaffErr] = useState(false);

  const blocked =
    r.status === "NEW" ? { icon: <Clock size={28} />, title: "Belum disetujui", text: "Kunjungan masih menunggu persetujuan Seksi PKL." }
    : r.status === "REJECTED" ? { icon: <ShieldX size={28} />, title: "Kunjungan ditolak", text: r.rejectReason ?? "" }
    : !isValidToday(r) ? { icon: <AlertTriangle size={28} />, title: "Tidak berlaku hari ini", text: `Berlaku ${fmtRange(r.startDate, r.endDate)}.` }
    : null;

  const checkIn = () => {
    if (!staffId) return setStaffErr(true);
    actions.checkIn(r.id, staffId, user.name);
    toast(`${v.name} check-in ${fmtTime(new Date().toISOString())}`);
    onDone();
  };
  const checkOut = () => {
    actions.checkOut(open!.id, user.name);
    toast(`${v.name} check-out · ${fmtDuration(open!.checkInAt, new Date().toISOString())}`);
    onDone();
  };

  return (
    <div className={`a-result ${blocked ? "warn" : open ? "inside" : "ok"}`}>
      <div className="a-result-main">
        <Avatar name={v.name} photo={v.photo} size={88} />
        <div className="a-result-info">
          <div className="a-row tight"><h3>{v.name}</h3><StatusBadge status={r.status} /></div>
          <p>{r.company}</p>
          <div className="a-grid2 compact">
            <KV k="Identitas">{v.idType} · {maskId(v.idNumber)}</KV>
            <KV k="Keperluan">{masterLabel(db.masters.purposes, r.purposeId)}</KV>
            <KV k="Tujuan">{masterLabel(db.masters.floors, r.floorId)}</KV>
            <KV k="Berlaku">{fmtRange(r.startDate, r.endDate)}</KV>
          </div>
          {r.devices && (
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
          <span className="a-muted">Di dalam sejak <b>{fmtTime(open.checkInAt)}</b> ({fmtDuration(open.checkInAt, null)}) · pendamping {masterLabel(db.masters.staff, open.staffId)}</span>
          <Button kind="navy" icon={<LogOut size={18} />} onClick={checkOut}>Check-out</Button>
        </div>
      ) : (
        <div className="a-result-actions">
          <label className={`a-field inline${staffErr ? " invalid" : ""}`}>
            <span className="a-label">Staf pendamping</span>
            <select className="a-input" value={staffId} onChange={(e) => { setStaffId(e.target.value); setStaffErr(false); }}>
              <option value="">Pilih staf…</option>
              {activeStaff.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
            </select>
          </label>
          {visitsToday > 0 && <span className="a-muted small">Masuk ke-{visitsToday + 1} hari ini</span>}
          <Button kind="primary" icon={<LogIn size={18} />} onClick={checkIn}>Check-in</Button>
        </div>
      )}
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
