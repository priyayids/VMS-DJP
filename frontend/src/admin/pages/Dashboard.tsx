import { useMemo } from "react";
import { Link, useNavigate } from "react-router";
import { ArrowRight, CalendarCheck, ClipboardCheck, DoorOpen, TrendingUp } from "lucide-react";
import { isValidToday, masterLabel, today, useDb } from "../../prototype/store";
import { useAuth } from "../AdminApp";
import { Avatar, Card, fmtAgo, fmtDuration, fmtTime, PageHeader } from "../ui";

const localDay = (iso: string) => new Date(iso).toLocaleDateString("sv-SE");

export function Dashboard() {
  const db = useDb();
  const { user } = useAuth();
  const navigate = useNavigate();

  const s = useMemo(() => {
    const t = today();
    const month = t.slice(0, 7);
    const pending = db.requests.filter((r) => r.status === "NEW").sort((a, b) => a.createdAt.localeCompare(b.createdAt));
    const inside = db.attendance.filter((a) => !a.checkOutAt);
    const expectedToday = db.requests.filter((r) => r.status === "APPROVED" && isValidToday(r)).length;
    const monthVisits = db.attendance.filter((a) => localDay(a.checkInAt).startsWith(month)).length;

    const days = Array.from({ length: 14 }, (_, i) => {
      const d = new Date();
      d.setDate(d.getDate() - (13 - i));
      const key = d.toLocaleDateString("sv-SE");
      return {
        key,
        label: d.toLocaleDateString("id-ID", { day: "numeric" }),
        dow: d.toLocaleDateString("id-ID", { weekday: "short" }),
        n: db.attendance.filter((a) => localDay(a.checkInAt) === key).length,
      };
    });
    return { pending, inside, expectedToday, monthVisits, days, max: Math.max(1, ...days.map((d) => d.n)) };
  }, [db]);

  const vis = (requestId: string) => {
    const r = db.requests.find((x) => x.id === requestId)!;
    return { r, v: db.visitors.find((x) => x.id === r.visitorId)! };
  };
  const greet = new Date().getHours() < 11 ? "Selamat pagi" : new Date().getHours() < 15 ? "Selamat siang" : "Selamat sore";

  const stats = [
    { label: "Menunggu persetujuan", value: s.pending.length, icon: ClipboardCheck, tone: "yellow", to: "/admin/requests" },
    { label: "Dijadwalkan hari ini", value: s.expectedToday, icon: CalendarCheck, tone: "blue", to: "/admin/visits" },
    { label: "Sedang di dalam", value: s.inside.length, icon: DoorOpen, tone: "green", to: "/admin/visits" },
    { label: "Kunjungan bulan ini", value: s.monthVisits, icon: TrendingUp, tone: "navy", to: "/admin/report" },
  ];

  return (
    <>
      <PageHeader title={`${greet}, ${user.name.split(" ")[0]}`} sub="Ringkasan kunjungan Direktorat Jenderal Pajak." />

      <div className="a-stats">
        {stats.map(({ label, value, icon: Icon, tone, to }, i) => (
          <Link key={label} to={to} className={`a-stat ${tone}`} style={{ animationDelay: `${i * 60}ms` }}>
            <span className="a-stat-ico"><Icon size={22} /></span>
            <b>{value}</b>
            <span>{label}</span>
            <ArrowRight size={18} className="a-stat-go" />
          </Link>
        ))}
      </div>

      <div className="a-grid-dash">
        <Card title="Check-in 14 hari terakhir" className="a-chart-card">
          <div className="a-chart" role="img" aria-label="Grafik jumlah check-in per hari">
            {s.days.map((d) => (
              <div key={d.key} className={`a-bar-col${d.key === today() ? " today" : ""}`} title={`${d.dow} ${d.label}: ${d.n} check-in`}>
                <span className="a-bar-n">{d.n || ""}</span>
                <span className="a-bar" style={{ height: `${(d.n / s.max) * 100}%` }} />
                <span className="a-bar-l">{d.label}</span>
              </div>
            ))}
          </div>
        </Card>

        <Card
          title="Perlu persetujuan"
          actions={<Link className="a-link" to="/admin/requests">Lihat semua <ArrowRight size={14} /></Link>}
          pad={false}
        >
          {s.pending.length === 0 ? <p className="a-empty-sm">Semua pendaftaran sudah ditinjau.</p> : (
            <ul className="a-list">
              {s.pending.slice(0, 5).map((r) => {
                const v = db.visitors.find((x) => x.id === r.visitorId)!;
                return (
                  <li key={r.id} onClick={() => navigate(`/admin/requests?id=${r.id}`)} tabIndex={0} onKeyDown={(e) => e.key === "Enter" && navigate(`/admin/requests?id=${r.id}`)}>
                    <Avatar name={v.name} photo={v.photo} size={36} />
                    <div><b>{v.name}</b><span>{masterLabel(db.masters.purposes, r.purposeId)} · {masterLabel(db.masters.floors, r.floorId)}</span></div>
                    <span className="a-muted small">{fmtAgo(r.createdAt)}</span>
                  </li>
                );
              })}
            </ul>
          )}
        </Card>

        <Card
          title="Sedang di dalam gedung"
          actions={<Link className="a-link" to="/admin/visits">Kunjungan hari ini <ArrowRight size={14} /></Link>}
          pad={false}
          className="a-span2"
        >
          {s.inside.length === 0 ? <p className="a-empty-sm">Tidak ada tamu di dalam gedung.</p> : (
            <ul className="a-list cols">
              {s.inside.map((a) => {
                const { r, v } = vis(a.requestId);
                return (
                  <li key={a.id}>
                    <Avatar name={v.name} photo={v.photo} size={36} />
                    <div><b>{v.name}</b><span>{r.company} · {masterLabel(db.masters.floors, r.floorId)}</span></div>
                    <span className="a-muted small">{fmtTime(a.checkInAt)} · {fmtDuration(a.checkInAt, null)}</span>
                  </li>
                );
              })}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
