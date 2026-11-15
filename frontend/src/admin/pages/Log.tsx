import { useState } from "react";
import * as api from "../../api/admin";
import type { AuditOut } from "../../api/types";
import { useLoad } from "../useLoad";
import { DateCell, EventCell, TextCell } from "../cells";
import { personName } from "../format";
import { activity, ACTIVITY_CODES } from "../labels";
import { Card, fmtDate, PageHeader, SearchInput, Table, usePaging } from "../ui";

const FIELD: Record<string, string> = {
  name: "nama", phone: "no. HP", email: "email", id_type: "jenis identitas", id_type_id: "jenis identitas", id_number: "no. identitas",
  company_id: "instansi", role_id: "role", active: "status aktif", password: "kata sandi", photo: "foto profil",
  description: "keterangan", sort_order: "urutan",
};
const MASTER: Record<string, string> = {
  floors: "lantai", purposes: "keperluan", "escort-staff": "Seksi PERKASA", "device-types": "jenis perangkat", "device-brands": "merek perangkat",
};
const STATUS: Record<string, string> = { APPROVED: "disetujui", PENDING: "menunggu", REJECTED: "ditolak", CANCELLED: "dibatalkan" };

const str = (v: unknown) => (typeof v === "string" ? v : "");
const list = (v: unknown) => (Array.isArray(v) ? v.map((f) => FIELD[f] ?? f).join(", ") : "");
const day = (v: unknown) => (typeof v === "string" && v ? fmtDate(v) : "");

/** One plain sentence per event; codes and internal ids stay out of sight. */
function describe(a: AuditOut): string {
  if (a.description) return a.description; // rows imported from the old system already carry a sentence
  const d = a.detail ?? {};
  const who = a.entity_name ? personName(a.entity_name) : a.entity_id ? `data #${a.entity_id}` : "";
  const ticket = str(d.ticket_code) ? ` (tiket ${d.ticket_code})` : "";
  const changed = list(d.changed);
  const master = a.entity_type.startsWith("master:") ? MASTER[a.entity_type.slice(7)] ?? "data master" : "";
  switch (`${a.action} ${master ? "master" : a.entity_type}`) {
    case "REGISTER visit_request":
      return `${who} mendaftar kunjungan di kiosk${ticket}` + (list(d.visitor_changed) ? `; data diri diperbarui: ${list(d.visitor_changed)}` : "");
    case "APPROVE visit_request": return `Menyetujui kunjungan ${who}${ticket}`;
    case "REJECT visit_request": return `Menolak kunjungan ${who}${ticket}` + (str(d.reason) ? `. Alasan: ${d.reason}` : "");
    case "CHECK-IN visit_request": return `${who} masuk gedung${ticket}`;
    case "CHECK-OUT visit_request": return `${who} keluar gedung${ticket}`;
    case "EXPORT report": {
      const range = [day(d.from) || "awal", day(d.to) || "hari ini"].join(" – ");
      const extra = [STATUS[str(d.status)] && `status ${STATUS[str(d.status)]}`, str(d.q) && `pencarian "${d.q}"`].filter(Boolean).join(", ");
      return `Mengunduh laporan kunjungan ${range}${extra ? ` (${extra})` : ""}: ${d.rows ?? 0} baris`;
    }
    case "LOGIN user": return "Masuk ke dashboard admin";
    case "LOGIN_FAILED user": return `Percobaan masuk gagal dengan username "${str(d.username)}"`;
    case "CREATE user": return `Menambah pengguna ${who}` + (str(d.username) ? ` (@${d.username})` : "");
    case "DELETE user": return `Menghapus pengguna ${who}` + (str(d.username) ? ` (@${d.username})` : "");
    case "UPDATE user":
      if (d.restored) return `Memulihkan akun pengguna ${who}`;
      if (changed === "kata sandi") return `Mengganti kata sandi ${who}`;
      if (changed === "foto profil") return `Mengganti foto profil ${who}`;
      return `Mengubah pengguna ${who}` + (changed ? `: ${changed}` : "");
    case "UPDATE visitor": return `Mengubah data pengunjung ${who}` + (changed ? `: ${changed}` : "");
    case "VIEW_ID visitor": return `Melihat nomor identitas lengkap ${who}` + (str(d.via) === "device_form" ? " (formulir perangkat)" : "");
    case "VIEW_ID_IMAGE visitor": return `Membuka foto kartu identitas ${who}`;
    case "KIOSK_RETURNING_LOOKUP visitor": return `Kiosk mengenali ${who} sebagai pengunjung lama dan mengisi datanya otomatis`;
    case "CREATE master": return `Menambah ${master} "${str(d.name)}"`;
    case "UPDATE master": return `Mengubah ${master} "${str(d.name)}"` + (changed ? `: ${changed}` : "");
    case "CREATE role": return `Membuat role ${who}` + (Array.isArray(d.permissions) ? ` dengan ${d.permissions.length} permission` : "");
    case "UPDATE role": {
      const n = (v: unknown) => (Array.isArray(v) ? v.length : 0);
      return `Mengubah permission role ${who}: ${n(d.added)} ditambah, ${n(d.removed)} dicabut`;
    }
  }
  return [activity(a.action).label, who].filter(Boolean).join(" ") + ticket; // an action added later
}

export function Log() {
  const [q, setQ] = useState("");
  const [action, setAction] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const pg = usePaging("log", 15, [q, action, from, to]);
  const { data, error } = useLoad(() => api.audit({ q, action, from, to, limit: pg.limit, offset: pg.offset }), [q, action, from, to, pg.limit, pg.offset]);

  return (
    <>
      <PageHeader title="Log Aktivitas" sub="Catatan seluruh aktivitas petugas dan kiosk." />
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
            { key: "d", header: "Keterangan", render: (a) => <TextCell value={describe(a)} wrap /> },
          ]}
        />
      </Card>
    </>
  );
}
