import { Link, useNavigate } from "react-router";
import { ArrowRight, CalendarCheck, ClipboardCheck, DoorOpen, TrendingUp } from "lucide-react";
import { attendance, dashboard } from "../../api/admin";
import { useAuth } from "../AdminApp";
import { useLoad } from "../useLoad";
import { Avatar, Card, fmtAgo, fmtDuration, fmtTime, PageHeader } from "../ui";

export function Dashboard() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const { data: s, error } = useLoad(dashboard, [], true);
  const { data: inside } = useLoad(() => attendance("inside"), [], true);
  const greet = new Date().getHours() < 11 ? "Selamat pagi" : new Date().getHours() < 15 ? "Selamat siang" : "Selamat sore";
  const max = Math.max(1, ...(s?.last7.map((d) => d.count) ?? []));
  const todayKey = s?.last7.at(-1)?.date;

  const stats = [
    { label: "Menunggu persetujuan", value: s?.pending, icon: ClipboardCheck, tone: "yellow", to: "/admin/requests" },
    { label: "Dijadwalkan hari ini", value: s?.expected_today, icon: CalendarCheck, tone: "blue", to: "/admin/visits" },
    { label: "Sedang di dalam", value: s?.inside, icon: DoorOpen, tone: "green", to: "/admin/visits" },
    { label: "Kunjungan bulan ini", value: s?.month_visits, icon: TrendingUp, tone: "navy", to: "/admin/report" },
  ];

  return (
    <>
      <PageHeader title={`${greet}, ${user.name.split(" ")[0]}`} sub="Ringkasan kunjungan Direktorat Jenderal Pajak." />
      {error && <p className="a-error block" role="alert">{error}</p>}

      <div className="a-stats">
        {stats.map(({ label, value, icon: Icon, tone, to }, i) => (
          <Link key={label} to={to} className={`a-stat ${tone}`} style={{ animationDelay: `${i * 60}ms` }}>
            <span className="a-stat-ico"><Icon size={22} /></span>
            <b>{value ?? "–"}</b>
            <span>{label}</span>
            <ArrowRight size={18} className="a-stat-go" />
          </Link>
        ))}
      </div>

      <div className="a-grid-dash">
        <Card title="Check-in 7 hari terakhir" className="a-chart-card">
          <div className="a-chart" role="img" aria-label="Grafik jumlah check-in per hari">
            {s?.last7.map((d) => {
              const day = new Date(d.date + "T00:00");
              return (
                <div key={d.date} className={`a-bar-col${d.date === todayKey ? " today" : ""}`}
                  title={`${day.toLocaleDateString("id-ID", { weekday: "short", day: "numeric" })}: ${d.count} check-in`}>
                  <span className="a-bar-n">{d.count || ""}</span>
                  <span className="a-bar" style={{ height: `${(d.count / max) * 100}%` }} />
                  <span className="a-bar-l">{day.toLocaleDateString("id-ID", { day: "numeric" })}</span>
                </div>
              );
            })}
          </div>
        </Card>

        <Card title="Perlu persetujuan" pad={false}
          actions={<Link className="a-link" to="/admin/requests">Lihat semua <ArrowRight size={14} /></Link>}>
          {!s?.pending_list.length ? <p className="a-empty-sm">Semua pendaftaran sudah ditinjau.</p> : (
            <ul className="a-list">
              {s.pending_list.slice(0, 5).map((r) => (
                <li key={r.id} onClick={() => navigate(`/admin/requests?id=${r.id}`)} tabIndex={0}
                  onKeyDown={(e) => e.key === "Enter" && navigate(`/admin/requests?id=${r.id}`)}>
                  <Avatar name={r.visitor.name} size={36} />
                  <div><b>{r.visitor.name}</b><span>{r.purpose?.name ?? "–"} · {r.floor?.name ?? "–"}</span></div>
                  <span className="a-muted small">{fmtAgo(r.created_at)}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title="Sedang di dalam gedung" pad={false} className="a-span2"
          actions={<Link className="a-link" to="/admin/visits">Kunjungan hari ini <ArrowRight size={14} /></Link>}>
          {!inside?.length ? <p className="a-empty-sm">Tidak ada tamu di dalam gedung.</p> : (
            <ul className="a-list cols">
              {inside.map((a) => (
                <li key={a.id}>
                  <Avatar name={a.visitor_name} size={36} />
                  <div><b>{a.visitor_name}</b><span>{a.company ?? "–"} · {a.escort?.name ?? "–"}</span></div>
                  <span className="a-muted small">{fmtTime(a.checked_in_at)} · {fmtDuration(a.checked_in_at, null)}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
