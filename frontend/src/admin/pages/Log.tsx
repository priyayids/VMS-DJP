import { useState } from "react";
import { Download } from "lucide-react";
import * as api from "../../api/admin";
import { download } from "../../api/client";
import { errorMessage } from "../../api/errors";
import { useAuth } from "../AdminApp";
import { useLoad } from "../useLoad";
import { DateCell, EventCell, TextCell } from "../cells";
import { activity, ACTIVITY_CODES } from "../labels";
import { AlertDialog, Button, Card, PageHeader, SearchInput, Table, usePaging } from "../ui";

const EXPORT_LIMIT = 50_000; // the server's cap per file (backend/app/reports/router.py)

export function Log() {
  const [q, setQ] = useState("");
  const [action, setAction] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const pg = usePaging("log", 15, [q, action, from, to]);
  const { data, error } = useLoad(() => api.audit({ q, action, from, to, limit: pg.limit, offset: pg.offset }), [q, action, from, to, pg.limit, pg.offset]);
  const { can } = useAuth();
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ ok: true; rows: number; file: string } | { ok: false; error: string } | null>(null);

  const exportXlsx = async () => {
    setBusy(true);
    try {
      const file = `log-aktivitas_${from || "awal"}_${to || "hari-ini"}.xlsx`;
      await download(api.auditXlsxPath({ q, action, from, to }), file); // the export itself is logged
      setResult({ ok: true, rows: Math.min(data?.total ?? 0, EXPORT_LIMIT), file });
    } catch (e) {
      setResult({ ok: false, error: errorMessage(e) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader title="Log Aktivitas" sub="Catatan seluruh aktivitas petugas dan kiosk."
        actions={can("report.export") && <Button kind="navy" icon={<Download size={18} />} onClick={exportXlsx} disabled={!data?.total || busy}>{busy ? "Exporting…" : "Export to Excel"}</Button>} />
      <Card pad={false}>
        <div className="a-toolbar">
          <div className="a-row tight wrap">
            <select className="a-input sm" value={action} onChange={(e) => setAction(e.target.value)} aria-label="Filter aktivitas">
              <option value="">Semua aktivitas</option>
              {ACTIVITY_CODES.map((code) => <option key={code} value={code}>{activity(code).label}</option>)}
            </select>
            <input className="a-input sm" type="date" value={from} max={to || undefined} onChange={(e) => setFrom(e.target.value)} aria-label="Dari tanggal" />
            <span className="a-muted small">s/d</span>
            <input className="a-input sm" type="date" value={to} min={from || undefined} onChange={(e) => setTo(e.target.value)} aria-label="Sampai tanggal" />
          </div>
          <SearchInput value={q} onChange={setQ} placeholder="Cari pengguna atau keterangan…" />
        </div>
        {error && <p className="a-error block">{error}</p>}
        <Table
          rows={data?.items ?? []}
          paging={pg}
          total={data?.total ?? 0}
          columns={[
            { key: "t", header: "Waktu", width: 180, align: "right", render: (a) => <DateCell value={a.at} /> },
            { key: "u", header: "Pengguna", width: 200, render: (a) => <TextCell value={a.actor_name} kind="person" /> },
            { key: "a", header: "Aktivitas", width: 230, render: (a) => <EventCell code={a.action} /> },
            { key: "d", header: "Keterangan", render: (a) => <TextCell value={a.summary} wrap /> },
          ]}
        />
      </Card>
      {result && (result.ok ? (
        <AlertDialog kind="success" title="Ekspor berhasil" onClose={() => setResult(null)}>
          {result.rows.toLocaleString("id-ID")} baris diunduh sebagai <b>{result.file}</b>
          {(data?.total ?? 0) > EXPORT_LIMIT && <> (dibatasi {EXPORT_LIMIT.toLocaleString("id-ID")} baris terbaru; persempit tanggal untuk sisanya)</>}.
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
