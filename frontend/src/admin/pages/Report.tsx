import { useState } from "react";
import { Columns3, Download } from "lucide-react";
import * as api from "../../api/admin";
import { download } from "../../api/client";
import { errorMessage } from "../../api/errors";
import type { ReportRow, Status } from "../../api/types";
import { useLoad } from "../useLoad";
import { DateCell, EntityCell, NumberCell, StatusCell, TextCell } from "../cells";
import { AlertDialog, Button, Card, type Column, Field, fmtDate, fmtDuration, PageHeader, SearchInput, Table } from "../ui";

const today = () => new Date().toLocaleDateString("sv-SE");
const firstOfMonth = () => today().slice(0, 8) + "01";

// Export columns the default table leaves out; ticked ones are inserted before Status.
const EXTRA: Column<ReportRow>[] = [
  { key: "t", header: "Tiket", width: 120, render: (x) => <TextCell value={x.ticket_code} mono /> },
  { key: "e", header: "Selesai", width: 130, align: "right", render: (x) => <DateCell value={x.end_date} mode="date" /> },
  { key: "id", header: "No. identitas", render: (x) => <TextCell value={x.visitor_id_masked} mono /> },
  { key: "f", header: "Lantai", render: (x) => <TextCell value={x.floor} /> },
  { key: "es", header: "Pendamping", render: (x) => <TextCell value={x.escort} kind="person" /> },
  { key: "dv", header: "Perangkat", width: 100, align: "right", render: (x) => <NumberCell value={x.device_count} /> },
];
const COLS_KEY = "vms.report.columns";
const savedCols = (): string[] => {
  try { return JSON.parse(localStorage.getItem(COLS_KEY) ?? "[]"); } catch { return []; }
};

export function Report() {
  const [from, setFrom] = useState(firstOfMonth);
  const [to, setTo] = useState(today);
  const [status, setStatus] = useState<Status | "">("");
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ ok: true; rows: number; file: string } | { ok: false; error: string } | null>(null);
  const [cols, setCols] = useState(savedCols);
  const toggleCol = (key: string) => {
    const next = cols.includes(key) ? cols.filter((k) => k !== key) : [...cols, key];
    setCols(next);
    localStorage.setItem(COLS_KEY, JSON.stringify(next));
  };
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
      const file = `laporan-kunjungan_${from}_${to}.xlsx`;
      await download(api.reportXlsxPath(filters), file); // audited on the server
      setResult({ ok: true, rows: data?.total ?? 0, file });
    } catch (e) {
      setResult({ ok: false, error: errorMessage(e) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader title="Laporan Kunjungan" sub="Riwayat kunjungan. Nomor identitas disamarkan; setiap ekspor tercatat di log aktivitas."
        actions={<Button kind="navy" icon={<Download size={18} />} onClick={exportXlsx} disabled={!data?.total || busy}>{busy ? "Exporting…" : "Export to Excel"}</Button>} />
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
          <div className="a-toolbar-actions">
            <details className="a-cols">
              <summary className="a-btn ghost small"><Columns3 size={16} /> Kolom{cols.length ? ` (+${cols.length})` : ""}</summary>
              <div className="a-cols-menu">
                {EXTRA.map((c) => (
                  <label key={c.key}><input type="checkbox" checked={cols.includes(c.key)} onChange={() => toggleCol(c.key)} /> {c.header}</label>
                ))}
              </div>
            </details>
            <SearchInput value={q} onChange={setQ} placeholder="Cari nama, instansi, tiket…" />
          </div>
        </div>
        {error && <p className="a-error block">{error}</p>}
        <Table
          rows={rows}
          pageSize={12}
          empty="Tidak ada kunjungan pada rentang ini"
          columns={[
            { key: "d", header: "Tanggal", width: 130, align: "right", render: (x) => <DateCell value={x.start_date} mode="date" /> },
            { key: "i", header: "Masuk", width: 90, align: "right", render: (x) => <DateCell value={x.first_check_in} mode="time" /> },
            { key: "o", header: "Keluar", width: 110, align: "right", render: (x) => <DateCell value={x.last_check_out} mode="time" empty={x.first_check_in ? "Belum keluar" : undefined} /> },
            { key: "du", header: "Durasi", width: 120, align: "right", render: (x) => <NumberCell value={x.first_check_in ? fmtDuration(x.first_check_in, x.last_check_out) : null} /> },
            { key: "n", header: "Pengunjung", render: (x) => <EntityCell name={x.visitor_name} sub={x.company} subKind="company" /> },
            { key: "p", header: "Keperluan", render: (x) => <TextCell value={x.purpose} /> },
            ...EXTRA.filter((c) => cols.includes(c.key)),
            { key: "s", header: "Status", width: 120, render: (x) => <StatusCell status={x.status} /> },
          ]}
        />
      </Card>
      {result && (result.ok ? (
        <AlertDialog kind="success" title="Ekspor berhasil" onClose={() => setResult(null)}>
          {result.rows.toLocaleString("id-ID")} kunjungan ({fmtDate(from)} – {fmtDate(to)}) diunduh sebagai <b>{result.file}</b>.
          Periksa folder Unduhan.
        </AlertDialog>
      ) : (
        <AlertDialog kind="danger" title="Ekspor gagal" onClose={() => setResult(null)}>
          <p>File tidak terunduh. Alasan: {result.error}</p>
          <p>Coba lagi; jika masih gagal, hubungi administrator.</p>
        </AlertDialog>
      ))}
    </>
  );
}
