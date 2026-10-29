import { Link, useNavigate } from "react-router";
import { ArrowRight } from "lucide-react";
import { attendance, dashboard } from "../../api/admin";
import { useLoad } from "../useLoad";
import { DateCell, EntityCell, NumberCell } from "../cells";
import { companyName, personName } from "../format";
import { Card, fmtDuration, PageHeader } from "../ui";

export function Dashboard() {
  const navigate = useNavigate();
  const { data: s, error } = useLoad(dashboard, [], true);
  const { data: inside } = useLoad(() => attendance("inside"), [], true);
  const max = Math.max(1, ...(s?.last7.map((d) => d.count) ?? []));
  const todayKey = s?.last7.at(-1)?.date;

  const week = s?.last7.reduce((t, d) => t + d.count, 0) ?? 0;
  // Only a waiting approval asks for action, so only that figure is ever coloured.
  const stats = [
    { label: "Menunggu persetujuan", value: s?.pending, to: "/admin/requests", attention: !!s?.pending },
    { label: "Dijadwalkan hari ini", value: s?.expected_today, to: "/admin/visits" },
    { label: "Sedang di dalam gedung", value: s?.inside, to: "/admin/visits" },
    { label: "Check-in bulan ini", value: s?.month_visits, to: "/admin/report" },
  ];

  return (
    <>
      <PageHeader title="Dashboard" sub={new Date().toLocaleDateString("id-ID", { weekday: "long", day: "numeric", month: "long", year: "numeric" })} />
      {error && <p className="a-error block" role="alert">{error}</p>}

      <div className="a-stats">
        {stats.map(({ label, value, to, attention }) => (
          <Link key={label} to={to} className={`a-stat${attention ? " attention" : ""}`}>
            <span>{label}</span>
            <b>{value == null ? "—" : value.toLocaleString("id-ID")}</b>
          </Link>
        ))}
      </div>

      <div className="a-grid-dash">
        <Card title="Check-in 7 hari terakhir" className="a-chart-card" actions={<span className="a-muted small">Total {week.toLocaleString("id-ID")}</span>}>
          <div className="a-chart" role="img" aria-label="Grafik jumlah check-in per hari">
            {s?.last7.map((d) => {
              const day = new Date(d.date + "T00:00");
              return (
                <div key={d.date} className={`a-bar-col${d.date === todayKey ? " today" : ""}`}
                  title={`${day.toLocaleDateString("id-ID", { weekday: "short", day: "numeric" })}: ${d.count} check-in`}>
                  <span className="a-bar-n">{d.count || ""}</span>
                  <span className="a-bar" style={{ height: `${(d.count / max) * 100}%` }} />
                  <span className="a-bar-l">{day.toLocaleDateString("id-ID", { weekday: "short" })}<br />{day.getDate()}</span>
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
                  <div><EntityCell name={r.visitor.name} sub={`${r.purpose?.name ?? "—"} · ${r.floor?.name ?? "—"}`} /></div>
                  <DateCell value={r.created_at} mode="relative" />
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
                  <div><EntityCell name={a.visitor_name} sub={`${a.company ? companyName(a.company) : "—"} · ${a.escort ? personName(a.escort.name) : "—"}`} /></div>
                  <span className="a-list-meta"><DateCell value={a.checked_in_at} mode="time" /><NumberCell value={fmtDuration(a.checked_in_at, null)} /></span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
