import { useState } from "react";
import { Columns3, Download } from "lucide-react";
import * as api from "../../api/admin";
import { download } from "../../api/client";
import { errorMessage } from "../../api/errors";
import type { ReportRow, Status } from "../../api/types";
import { useLoad } from "../useLoad";
import { DateCell, NumberCell, StatusCell, TextCell } from "../cells";
import { AlertDialog, Button, Card, type Column, Field, fmtDate, PageHeader, SearchInput, Table, usePaging } from "../ui";

const today = () => new Date().toLocaleDateString("sv-SE");
const firstOfMonth = () => today().slice(0, 8) + "01";
const minutes = (x: ReportRow) =>
  x.check_in && x.check_out ? Math.round((new Date(x.check_out).getTime() - new Date(x.check_in).getTime()) / 60000) : null;

// Same keys, headers and order as COLUMNS in backend/app/reports/router.py: the Excel holds exactly what is visible.
// Every column left-aligned, as in the legacy report.
const COLUMNS: Column<ReportRow>[] = [
  { key: "ticket", header: "Tiket", render: (x) => <TextCell value={x.ticket_code} mono /> },
  { key: "in", header: "Check-in", render: (x) => <DateCell value={x.check_in} /> },
  { key: "out", header: "Check-out", render: (x) => <DateCell value={x.check_out} empty={x.check_in ? "Belum keluar" : undefined} /> },
  { key: "entry", header: "Masuk ke-", render: (x) => <TextCell value={x.entry_no ? `${x.entry_no}/${x.entry_count}` : null} /> },
  { key: "duration", header: "Durasi (menit)", render: (x) => <NumberCell value={minutes(x)} /> },
  { key: "id_number", header: "No. identitas", render: (x) => <TextCell value={x.visitor_id_masked} mono /> },
  { key: "name", header: "Nama", render: (x) => <TextCell value={x.visitor_name} kind="person" /> },
  { key: "company", header: "Instansi", render: (x) => <TextCell value={x.company} kind="company" /> },
  { key: "escort", header: "Pendamping", render: (x) => <TextCell value={x.escort} kind="person" /> },
  { key: "purpose", header: "Keperluan", render: (x) => <TextCell value={x.purpose} /> },
  { key: "details", header: "Detail", render: (x) => <TextCell value={x.details} /> },
  { key: "floor", header: "Lantai", render: (x) => <TextCell value={x.floor} /> },
  { key: "devices", header: "Jumlah perangkat", render: (x) => <NumberCell value={x.device_count} /> },
  { key: "status", header: "Status", render: (x) => <StatusCell status={x.status} /> },
];
// The legacy report's columns, plus the entry number for visitors who check in more than once.
const DEFAULT = ["in", "out", "entry", "id_number", "name", "company", "escort", "purpose", "details"];
const COLS_KEY = "vms.report.visible-columns"; // new key: the old one stored extra columns, not visible ones
const savedCols = (): string[] => {
  try {
    const keys = JSON.parse(localStorage.getItem(COLS_KEY) ?? "null");
    return Array.isArray(keys) && keys.length ? keys : DEFAULT;
  } catch {
    return DEFAULT;
  }
};

export function Report() {
  const [from, setFrom] = useState(firstOfMonth);
  const [to, setTo] = useState(today);
  const [status, setStatus] = useState<Status | "">("");
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ ok: true; rows: number; file: string } | { ok: false; error: string } | null>(null);
  const [cols, setColsState] = useState(savedCols);
  const setCols = (next: string[]) => {
    setColsState(next);
    localStorage.setItem(COLS_KEY, JSON.stringify(next));
  };
  const toggleCol = (key: string) => setCols(cols.includes(key) ? cols.filter((k) => k !== key) : [...cols, key]);
  const visible = COLUMNS.filter((c) => cols.includes(c.key)); // always in the fixed order above
  const filters = { from, to, status: status || undefined, q };
  const pg = usePaging("report", 12, [from, to, status, q]);
  const { data, error } = useLoad(() => api.report({ ...filters, limit: pg.limit, offset: pg.offset }), [from, to, status, q, pg.limit, pg.offset]);
  const avgMin = data?.avg_minutes ?? 0;

  const exportXlsx = async () => {
    setBusy(true);
    try {
      const file = `laporan-kunjungan_${from}_${to}.xlsx`;
      await download(api.reportXlsxPath({ ...filters, cols: visible.map((c) => c.key).join(",") }), file); // audited
      setResult({ ok: true, rows: data?.total ?? 0, file });
    } catch (e) {
      setResult({ ok: false, error: errorMessage(e) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader title="Laporan Kunjungan" sub="Rekap kunjungan untuk laporan dan audit."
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
            <div><b>{(data?.visits ?? 0).toLocaleString("id-ID")}</b><span>Kunjungan</span></div>
            <div><b>{(data?.people ?? 0).toLocaleString("id-ID")}</b><span>Orang</span></div>
            <div><b>{avgMin >= 60 ? `${Math.floor(avgMin / 60)}j ${avgMin % 60}m` : `${avgMin}m`}</b><span>Rata-rata durasi</span></div>
          </div>
        </div>
      </Card>
      <Card pad={false} className="a-report">
        <div className="a-toolbar">
          <span className="a-muted">{fmtDate(from)} – {fmtDate(to)}</span>
          <div className="a-toolbar-actions">
            <details className="a-cols">
              <summary className="a-btn ghost small"><Columns3 size={16} /> Kolom ({visible.length})</summary>
              <div className="a-cols-menu">
                {COLUMNS.map((c) => (
                  <label key={c.key}>
                    <input type="checkbox" checked={cols.includes(c.key)} onChange={() => toggleCol(c.key)}
                      disabled={cols.includes(c.key) && visible.length === 1} /> {c.header}
                  </label>
                ))}
                <button type="button" className="a-link a-cols-reset" onClick={() => setCols(DEFAULT)}>Kembali ke default</button>
              </div>
            </details>
            <SearchInput value={q} onChange={setQ} placeholder="Cari nama, instansi, tiket…" />
          </div>
        </div>
        {error && <p className="a-error block">{error}</p>}
        <Table rows={data?.items ?? []} paging={pg} total={data?.total ?? 0} empty="Tidak ada kunjungan pada rentang ini" columns={visible} />
      </Card>
      {result && (result.ok ? (
        <AlertDialog kind="success" title="Ekspor berhasil" onClose={() => setResult(null)}>
          {result.rows.toLocaleString("id-ID")} baris ({fmtDate(from)} – {fmtDate(to)}, {visible.length} kolom) diunduh sebagai <b>{result.file}</b>.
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
