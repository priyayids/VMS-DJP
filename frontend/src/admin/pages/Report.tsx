import { useMemo, useState } from "react";
import { Download } from "lucide-react";
import { actions, maskId, masterLabel, today, useDb } from "../../prototype/store";
import { useAuth } from "../AdminApp";
import { Avatar, Button, Card, Field, fmtDate, fmtDuration, fmtTime, PageHeader, SearchInput, Table, useToast } from "../ui";

const firstOfMonth = () => today().slice(0, 8) + "01";

export function Report() {
  const db = useDb();
  const { user } = useAuth();
  const toast = useToast();
  const [from, setFrom] = useState(firstOfMonth);
  const [to, setTo] = useState(today);
  const [purpose, setPurpose] = useState("");
  const [q, setQ] = useState("");

  const rows = useMemo(() => {
    const s = q.trim().toLowerCase();
    return db.attendance
      .map((a) => {
        const r = db.requests.find((x) => x.id === a.requestId)!;
        const v = db.visitors.find((x) => x.id === r.visitorId)!;
        return { id: a.id, a, r, v, day: new Date(a.checkInAt).toLocaleDateString("sv-SE") };
      })
      .filter((x) => x.day >= from && x.day <= to)
      .filter((x) => !purpose || x.r.purposeId === purpose)
      .filter((x) => !s || [x.v.name, x.r.company, x.r.ticket].some((f) => f.toLowerCase().includes(s)))
      .sort((a, b) => b.a.checkInAt.localeCompare(a.a.checkInAt));
  }, [db, from, to, purpose, q]);

  const finished = rows.filter((x) => x.a.checkOutAt);
  const avgMin = finished.length
    ? Math.round(finished.reduce((t, x) => t + (new Date(x.a.checkOutAt!).getTime() - new Date(x.a.checkInAt).getTime()), 0) / finished.length / 60000)
    : 0;

  const exportCsv = () => {
    // shortcut: prototype exports CSV in the browser; the real export is an XLSX generated and audited by the backend.
    const head = ["Tanggal", "Masuk", "Keluar", "Tiket", "Nama", "Jenis ID", "No. ID (disamarkan)", "Instansi", "Keperluan", "Lantai", "Staf pendamping"];
    const esc = (s: string) => `"${s.replace(/"/g, '""')}"`;
    const lines = rows.map((x) => [
      x.day, fmtTime(x.a.checkInAt), x.a.checkOutAt ? fmtTime(x.a.checkOutAt) : "", x.r.ticket, x.v.name, x.v.idType, maskId(x.v.idNumber),
      x.r.company, masterLabel(db.masters.purposes, x.r.purposeId), masterLabel(db.masters.floors, x.r.floorId), masterLabel(db.masters.staff, x.a.staffId),
    ].map(esc).join(","));
    const blob = new Blob(["﻿" + [head.map(esc).join(","), ...lines].join("\n")], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `laporan-kunjungan_${from}_${to}.csv`;
    a.click();
    URL.revokeObjectURL(a.href);
    actions.logExport(user.name, `Ekspor laporan ${from} s.d. ${to} (${rows.length} baris)`);
    toast(`${rows.length} baris diekspor`);
  };

  return (
    <>
      <PageHeader
        title="Laporan Kunjungan"
        sub="Riwayat check-in dan check-out. Setiap ekspor tercatat di log aktivitas."
        actions={<Button kind="navy" icon={<Download size={18} />} onClick={exportCsv} disabled={!rows.length}>Ekspor</Button>}
      />
      <Card>
        <div className="a-filters">
          <Field label="Dari tanggal"><input type="date" className="a-input" value={from} max={to} onChange={(e) => setFrom(e.target.value)} /></Field>
          <Field label="Sampai tanggal"><input type="date" className="a-input" value={to} min={from} onChange={(e) => setTo(e.target.value)} /></Field>
          <Field label="Keperluan">
            <select className="a-input" value={purpose} onChange={(e) => setPurpose(e.target.value)}>
              <option value="">Semua</option>
              {db.masters.purposes.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
            </select>
          </Field>
          <div className="a-stats-inline compact">
            <div><b>{rows.length}</b><span>Kunjungan</span></div>
            <div><b>{new Set(rows.map((x) => x.v.id)).size}</b><span>Orang</span></div>
            <div><b>{avgMin >= 60 ? `${Math.floor(avgMin / 60)}j ${avgMin % 60}m` : `${avgMin}m`}</b><span>Rata-rata durasi</span></div>
          </div>
        </div>
      </Card>
      <Card pad={false}>
        <div className="a-toolbar">
          <span className="a-muted">{fmtDate(from)} – {fmtDate(to)}</span>
          <SearchInput value={q} onChange={setQ} placeholder="Cari nama, instansi, tiket…" />
        </div>
        <Table
          rows={rows}
          pageSize={12}
          empty="Tidak ada kunjungan pada rentang ini"
          columns={[
            { key: "d", header: "Tanggal", width: 130, render: (x) => fmtDate(x.day) },
            { key: "i", header: "Masuk", width: 80, render: (x) => fmtTime(x.a.checkInAt) },
            { key: "o", header: "Keluar", width: 80, render: (x) => (x.a.checkOutAt ? fmtTime(x.a.checkOutAt) : <span className="a-badge green">di dalam</span>) },
            { key: "du", header: "Durasi", width: 120, render: (x) => <span className="nowrap">{fmtDuration(x.a.checkInAt, x.a.checkOutAt)}</span> },
            { key: "n", header: "Pengunjung", render: (x) => <div className="a-person"><Avatar name={x.v.name} photo={x.v.photo} size={30} /><div><b>{x.v.name}</b><span>{x.r.company}</span></div></div> },
            { key: "p", header: "Keperluan", render: (x) => masterLabel(db.masters.purposes, x.r.purposeId) },
            { key: "s", header: "Pendamping", render: (x) => masterLabel(db.masters.staff, x.a.staffId) },
          ]}
        />
      </Card>
    </>
  );
}
