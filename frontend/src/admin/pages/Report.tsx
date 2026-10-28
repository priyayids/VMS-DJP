import { useState } from "react";
import { Download } from "lucide-react";
import * as api from "../../api/admin";
import { download } from "../../api/client";
import { errorMessage } from "../../api/errors";
import type { Status } from "../../api/types";
import { useLoad } from "../useLoad";
import { Avatar, Button, Card, Field, fmtDate, fmtDuration, fmtTime, PageHeader, SearchInput, StatusBadge, Table, useToast } from "../ui";

const today = () => new Date().toLocaleDateString("sv-SE");
const firstOfMonth = () => today().slice(0, 8) + "01";

export function Report() {
  const toast = useToast();
  const [from, setFrom] = useState(firstOfMonth);
  const [to, setTo] = useState(today);
  const [status, setStatus] = useState<Status | "">("");
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const filters = { from, to, status: status || undefined, q };
  // shortcut: the table shows the first 200 rows of the range; the Excel export contains all of them
  const { data, error } = useLoad(() => api.report({ ...filters, limit: 200 }), [from, to, status, q]);
  const rows = data?.items ?? [];
  const finished = rows.filter((x) => x.first_check_in && x.last_check_out);
  const avgMin = finished.length
    ? Math.round(finished.reduce((t, x) => t + (new Date(x.last_check_out!).getTime() - new Date(x.first_check_in!).getTime()), 0) / finished.length / 60000)
    : 0;

  const exportXlsx = async () => {
    setBusy(true);
    try {
      await download(api.reportXlsxPath(filters), `laporan-kunjungan_${from}_${to}.xlsx`); // audited on the server
      toast(`${data?.total ?? 0} baris diekspor`);
    } catch (e) {
      toast(errorMessage(e), "err");
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader title="Laporan Kunjungan" sub="Riwayat kunjungan. Nomor identitas disamarkan; setiap ekspor tercatat di log aktivitas."
        actions={<Button kind="navy" icon={<Download size={18} />} onClick={exportXlsx} disabled={!data?.total || busy}>Ekspor Excel</Button>} />
      <Card>
        <div className="a-filters">
          <Field label="Dari tanggal"><input type="date" className="a-input" value={from} max={to} onChange={(e) => setFrom(e.target.value)} /></Field>
          <Field label="Sampai tanggal"><input type="date" className="a-input" value={to} min={from} onChange={(e) => setTo(e.target.value)} /></Field>
          <Field label="Status">
            <select className="a-input" value={status} onChange={(e) => setStatus(e.target.value as Status | "")}>
              <option value="">Semua</option><option value="APPROVED">Disetujui</option><option value="PENDING">Menunggu</option><option value="REJECTED">Ditolak</option>
            </select>
          </Field>
          <div className="a-stats-inline compact">
            <div><b>{data?.total ?? 0}</b><span>Kunjungan</span></div>
            <div><b>{new Set(rows.map((x) => x.visitor_name)).size}</b><span>Orang (halaman ini)</span></div>
            <div><b>{avgMin >= 60 ? `${Math.floor(avgMin / 60)}j ${avgMin % 60}m` : `${avgMin}m`}</b><span>Rata-rata durasi</span></div>
          </div>
        </div>
      </Card>
      <Card pad={false}>
        <div className="a-toolbar">
          <span className="a-muted">{fmtDate(from)} – {fmtDate(to)}</span>
          <SearchInput value={q} onChange={setQ} placeholder="Cari nama, instansi, tiket…" />
        </div>
        {error && <p className="a-error block">{error}</p>}
        <Table
          rows={rows}
          pageSize={12}
          empty="Tidak ada kunjungan pada rentang ini"
          columns={[
            { key: "d", header: "Tanggal", width: 130, render: (x) => fmtDate(x.start_date) },
            { key: "i", header: "Masuk", width: 80, render: (x) => (x.first_check_in ? fmtTime(x.first_check_in) : "–") },
            { key: "o", header: "Keluar", width: 80, render: (x) => (x.last_check_out ? fmtTime(x.last_check_out) : x.first_check_in ? <span className="a-badge green">di dalam</span> : "–") },
            { key: "du", header: "Durasi", width: 120, render: (x) => (x.first_check_in ? <span className="nowrap">{fmtDuration(x.first_check_in, x.last_check_out)}</span> : "–") },
            { key: "n", header: "Pengunjung", render: (x) => <div className="a-person"><Avatar name={x.visitor_name} size={30} /><div><b>{x.visitor_name}</b><span>{x.company ?? "–"}</span></div></div> },
            { key: "p", header: "Keperluan", render: (x) => x.purpose ?? "–" },
            { key: "s", header: "Status", width: 120, render: (x) => <StatusBadge status={x.status} /> },
          ]}
        />
      </Card>
    </>
  );
}
