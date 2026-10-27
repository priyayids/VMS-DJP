import { useState } from "react";
import * as api from "../../api/admin";
import type { AuditOut } from "../../api/types";
import { useLoad } from "../useLoad";
import { Badge, Card, fmtDateTime, PageHeader, SearchInput, Table } from "../ui";

const TONE: Record<string, "gray" | "blue" | "green" | "yellow" | "red" | "navy"> = {
  REGISTER: "blue", APPROVE: "green", REJECT: "red", "CHECK-IN": "navy", "CHECK-OUT": "gray", EXPORT: "yellow", CREATE: "blue",
  UPDATE: "gray", LOGIN: "gray", LOGIN_FAILED: "red", VIEW_ID: "yellow", VIEW_ID_IMAGE: "yellow", KIOSK_RETURNING_LOOKUP: "yellow",
};
const ACTIONS = Object.keys(TONE);

function describe(a: AuditOut): string {
  if (a.description) return a.description; // imported legacy rows
  const d = a.detail ?? {};
  const bits = [a.entity_type, a.entity_id ? `#${a.entity_id}` : ""];
  if (typeof d.ticket_code === "string") bits.push(`tiket ${d.ticket_code}`);
  if (Array.isArray(d.changed) && d.changed.length) bits.push(`ubah: ${d.changed.join(", ")}`);
  if (typeof d.reason === "string") bits.push(`alasan: ${d.reason}`);
  if (typeof d.username === "string") bits.push(`username: ${d.username}`);
  if (typeof d.rows === "number") bits.push(`${d.rows} baris`);
  return bits.filter(Boolean).join(" · ");
}

export function Log() {
  const [q, setQ] = useState("");
  const [action, setAction] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  // shortcut: newest 200 events per filter; narrow by date/action to look further back
  const { data, error } = useLoad(() => api.audit({ q, action, from, to, limit: 200 }), [q, action, from, to]);

  return (
    <>
      <PageHeader title="Log Aktivitas" sub="Jejak audit seluruh tindakan petugas dan kiosk. Tidak dapat diubah atau dihapus." />
      <Card pad={false}>
        <div className="a-toolbar">
          <select className="a-input sm" value={action} onChange={(e) => setAction(e.target.value)} aria-label="Filter aktivitas">
            <option value="">Semua aktivitas</option>
            {ACTIONS.map((a) => <option key={a}>{a}</option>)}
          </select>
          <input className="a-input sm" type="date" value={from} onChange={(e) => setFrom(e.target.value)} aria-label="Dari tanggal" />
          <input className="a-input sm" type="date" value={to} onChange={(e) => setTo(e.target.value)} aria-label="Sampai tanggal" />
          <SearchInput value={q} onChange={setQ} placeholder="Cari pengguna atau keterangan…" />
        </div>
        {error && <p className="a-error block">{error}</p>}
        <Table
          rows={data?.items ?? []}
          pageSize={15}
          columns={[
            { key: "t", header: "Waktu", width: 200, render: (a) => <span className="a-muted">{fmtDateTime(a.at)}</span> },
            { key: "u", header: "Pengguna", width: 200, render: (a) => a.actor_name },
            { key: "a", header: "Aktivitas", width: 170, render: (a) => <Badge tone={TONE[a.action] ?? "gray"}>{a.action}</Badge> },
            { key: "d", header: "Keterangan", render: describe },
          ]}
        />
      </Card>
    </>
  );
}
