import { useMemo, useState } from "react";
import { useDb } from "../../prototype/store";
import { Badge, Card, fmtDateTime, PageHeader, SearchInput, Table } from "../ui";

const TONE: Record<string, "gray" | "blue" | "green" | "yellow" | "red" | "navy"> = {
  REGISTER: "blue", APPROVE: "green", REJECT: "red", "CHECK-IN": "navy", "CHECK-OUT": "gray", EXPORT: "yellow", CREATE: "blue", UPDATE: "gray",
};

export function Log() {
  const db = useDb();
  const [q, setQ] = useState("");
  const [action, setAction] = useState("");
  const actionsList = useMemo(() => [...new Set(db.audit.map((a) => a.action))].sort(), [db.audit]);

  const rows = useMemo(() => {
    const s = q.trim().toLowerCase();
    return db.audit
      .filter((a) => !action || a.action === action)
      .filter((a) => !s || [a.user, a.description].some((x) => x.toLowerCase().includes(s)));
  }, [db.audit, q, action]);

  return (
    <>
      <PageHeader title="Log Aktivitas" sub="Jejak audit seluruh tindakan petugas dan kiosk. Tidak dapat diubah atau dihapus." />
      <Card pad={false}>
        <div className="a-toolbar">
          <select className="a-input sm" value={action} onChange={(e) => setAction(e.target.value)} aria-label="Filter aktivitas">
            <option value="">Semua aktivitas</option>
            {actionsList.map((a) => <option key={a}>{a}</option>)}
          </select>
          <SearchInput value={q} onChange={setQ} placeholder="Cari pengguna atau keterangan…" />
        </div>
        <Table
          rows={rows}
          pageSize={15}
          columns={[
            { key: "t", header: "Waktu", width: 200, render: (a) => <span className="a-muted">{fmtDateTime(a.at)}</span> },
            { key: "u", header: "Pengguna", width: 200, render: (a) => (a.user === "kiosk" ? <Badge>Kiosk</Badge> : a.user) },
            { key: "a", header: "Aktivitas", width: 140, render: (a) => <Badge tone={TONE[a.action] ?? "gray"}>{a.action}</Badge> },
            { key: "d", header: "Keterangan", render: (a) => a.description },
          ]}
        />
      </Card>
    </>
  );
}
