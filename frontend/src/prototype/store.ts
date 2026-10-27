// PROTOTYPE ONLY: an in-browser stand-in for the Spring Boot API + PostgreSQL.
// Shape mirrors the planned target schema (visitor / visit_request / attendance / masters / app_user / audit_event).
// Persisted in localStorage so the kiosk tab and the admin tab share data; replaced wholesale by API calls later.
import { useSyncExternalStore } from "react";
import type { DeviceRow, IdType } from "../types";

export type Role = "SUPER_ADMIN" | "SEKSI_PKL" | "SECURITY";
export type RequestStatus = "NEW" | "APPROVED" | "REJECTED";

export interface MasterItem { id: string; label: string; hint?: string; active: boolean }
export interface Visitor {
  id: string; idType: IdType; idNumber: string; name: string; phone: string; email: string;
  company: string; photo: string | null; createdAt: string;
}
export interface VisitRequest {
  id: string; ticket: string; visitorId: string; company: string; purposeId: string; floorId: string;
  startDate: string; endDate: string; details: string; docNumber: string; status: RequestStatus;
  devices: DeviceRow[] | null; staffId: string | null; seksiPkl: string | null;
  createdAt: string; decidedBy?: string; decidedAt?: string; rejectReason?: string;
}
export interface Attendance { id: string; requestId: string; checkInAt: string; checkOutAt: string | null; staffId: string; by: string }
export interface User { id: string; name: string; username: string; role: Role; active: boolean }
export interface AuditEvent { id: string; at: string; user: string; action: string; description: string }

export interface Masters {
  floors: MasterItem[]; purposes: MasterItem[]; staff: MasterItem[]; deviceTypes: MasterItem[]; deviceBrands: MasterItem[];
}
export interface Db {
  version: number;
  visitors: Visitor[]; requests: VisitRequest[]; attendance: Attendance[];
  users: User[]; audit: AuditEvent[]; masters: Masters;
}

const KEY = "djp-vms-prototype-db";
const VERSION = 3; // bump to reseed browsers holding older demo data

// ---------- seed ----------
const day = (offset: number) => {
  const d = new Date();
  d.setDate(d.getDate() + offset);
  return d.toLocaleDateString("sv-SE");
};
const at = (offset: number, h: number, m: number) => {
  const d = new Date();
  d.setDate(d.getDate() + offset);
  d.setHours(h, m, 0, 0);
  return d.toISOString();
};
let rnd = 7;
const rand = () => ((rnd = (rnd * 16807) % 2147483647) / 2147483647);
const pick = <T,>(a: T[]) => a[Math.floor(rand() * a.length)];
export const uid = () => crypto.randomUUID();

const TICKET_ABC = "ABCDEFGHJKMNPQRSTUVWXYZ23456789";
export const newTicket = () => {
  const b = crypto.getRandomValues(new Uint8Array(8));
  const c = Array.from(b, (x) => TICKET_ABC[x % TICKET_ABC.length]).join("");
  return `${c.slice(0, 4)}-${c.slice(4)}`;
};
const seedTicket = () => {
  const c = Array.from({ length: 8 }, () => TICKET_ABC[Math.floor(rand() * TICKET_ABC.length)]).join("");
  return `${c.slice(0, 4)}-${c.slice(4)}`;
};

function seed(): Db {
  rnd = 7;
  const masters: Masters = {
    purposes: [
      { id: "p1", label: "Rapat / Pertemuan", hint: "Dengan pegawai DJP", active: true },
      { id: "p2", label: "Pekerjaan Teknis", hint: "Vendor / pemeliharaan", active: true },
      { id: "p3", label: "Pengantaran Dokumen", hint: "Surat / berkas", active: true },
      { id: "p4", label: "Lainnya", hint: "Jelaskan di detail keperluan", active: true },
    ],
    floors: [
      { id: "f1", label: "Lantai 1", hint: "Lobi & layanan", active: true },
      { id: "f2", label: "Lantai 2", active: true },
      { id: "f3", label: "Lantai 3", active: true },
      { id: "f5", label: "Lantai 5", active: true },
      { id: "dc", label: "Data Center", hint: "Akses terbatas", active: true },
    ],
    staff: [
      { id: "s1", label: "Andi Pratama", hint: "andi.pratama", active: true },
      { id: "s2", label: "Sari Wulandari", hint: "sari.w", active: true },
      { id: "s3", label: "Rizky Hidayat", hint: "rizky.h", active: true },
      { id: "s4", label: "Maya Kartika", hint: "maya.k", active: false },
    ],
    deviceTypes: ["Laptop", "Server", "Switch", "Hard disk", "Router"].map((l, i) => ({ id: `dt${i}`, label: l, active: true })),
    deviceBrands: ["Lenovo", "Dell", "HP", "Cisco", "Asus"].map((l, i) => ({ id: `db${i}`, label: l, active: true })),
  };

  const users: User[] = [
    { id: "u1", name: "Administrator", username: "admin", role: "SUPER_ADMIN", active: true },
    { id: "u2", name: "Dewi Lestari", username: "dewi.pkl", role: "SEKSI_PKL", active: true },
    { id: "u3", name: "Hendra Gunawan", username: "hendra.pkl", role: "SEKSI_PKL", active: true },
    { id: "u4", name: "Bambang Sutrisno", username: "pos.security", role: "SECURITY", active: true },
  ];

  const people: [string, string, IdType][] = [
    ["BUDI SANTOSO", "PT Contoh Sejahtera", "KTP"], ["SITI RAHMAWATI", "CV Mitra Data", "KTP"],
    ["AGUS SETIAWAN", "PT Jaringan Nusantara", "SIM"], ["RINA MARLINA", "Universitas Indonesia", "KTP"],
    ["JOHN MILLER", "Oracle Asia Pacific", "PASPOR"], ["DEDI KURNIAWAN", "PT Server Prima", "KTP"],
    ["LINA HARTONO", "KPP Pratama Menteng", "KTP"], ["FAJAR NUGROHO", "PT Solusi Infrastruktur", "KTP"],
    ["YUKI TANAKA", "NEC Indonesia", "PASPOR"], ["IWAN SETIADI", "PT Kurir Cepat", "SIM"],
    ["NUR AINI", "BPKP", "KTP"], ["HARIS MUNANDAR", "PT Data Aman", "KTP"],
  ];
  const visitors: Visitor[] = people.map(([name, company, idType], i) => ({
    id: `v${i + 1}`, idType, name, company,
    idNumber: i === 0 ? "3174012345670001" : idType === "KTP" ? `3174${String(1000000000 + i * 7919).padStart(10, "0")}${String(i + 1).padStart(2, "0")}`
      : idType === "SIM" ? `12345678${String(900000 + i * 13)}` : `X${String(1234567 + i * 31)}`,
    phone: `08${String(1234567890 + i * 1111).slice(0, 10)}`,
    email: `${name.split(" ")[0].toLowerCase()}@${company.toLowerCase().replace(/[^a-z]/g, "").slice(0, 10)}.co.id`,
    photo: null, createdAt: at(-40 + i, 9, 0),
  }));

  const requests: VisitRequest[] = [];
  const attendance: Attendance[] = [];
  const audit: AuditEvent[] = [];
  const details = ["Rapat koordinasi pengadaan", "Pemeliharaan perangkat jaringan", "Pengantaran berkas pemeriksaan", "Presentasi solusi", "Audit sistem", "Penggantian hard disk server"];

  for (let i = 0; i < 34; i++) {
    const v = visitors[i % visitors.length];
    const offset = i < 6 ? 0 : i < 10 ? Math.floor(rand() * 3) + 1 : -Math.floor(rand() * 28) - 1; // today, upcoming, past
    const multi = rand() < 0.2;
    const purposeId = pick(["p1", "p1", "p2", "p3", "p4"]);
    const floorId = purposeId === "p2" && rand() < 0.6 ? "dc" : pick(["f1", "f2", "f3", "f5"]);
    const withDevices = floorId === "dc";
    const status: RequestStatus = offset > 0 ? (rand() < 0.5 ? "NEW" : "APPROVED") : i < 3 ? "NEW" : rand() < 0.12 ? "REJECTED" : "APPROVED";
    const decider = pick(["Dewi Lestari", "Hendra Gunawan"]);
    const r: VisitRequest = {
      id: `r${i + 1}`, ticket: seedTicket(), visitorId: v.id, company: v.company, purposeId, floorId,
      startDate: day(offset), endDate: day(offset + (multi ? 2 : 0)), details: pick(details), docNumber: rand() < 0.4 ? `ND-${100 + i}/PJ/2026` : "",
      status, devices: withDevices ? [{ type: pick(["Laptop", "Server", "Hard disk"]), brand: pick(["Dell", "Lenovo", "HP"]), purpose: "Pemeliharaan" }] : null,
      staffId: withDevices ? pick(["s1", "s2", "s3"]) : null, seksiPkl: withDevices ? decider : null,
      // Registered and decided in the past, even for upcoming visits — no audit event may be in the future.
      createdAt: at(Math.min(offset, 0) - 2, 8 + Math.floor(rand() * 8), Math.floor(rand() * 60)),
      ...(status !== "NEW" && { decidedBy: decider, decidedAt: at(Math.min(offset, 0) - 1, 15, 10) }),
      ...(status === "REJECTED" && { rejectReason: "Jadwal bentrok dengan pemeliharaan gedung" }),
    };
    requests.push(r);
    audit.push({ id: uid(), at: r.createdAt, user: "kiosk", action: "REGISTER", description: `Pendaftaran ${r.ticket} (${v.name})` });
    if (r.decidedAt) audit.push({ id: uid(), at: r.decidedAt, user: decider, action: status === "APPROVED" ? "APPROVE" : "REJECT", description: `${status === "APPROVED" ? "Menyetujui" : "Menolak"} ${r.ticket}` });

    if (status === "APPROVED" && offset <= 0) {
      const today = offset === 0;
      // Today: some still inside, some left, some not arrived yet.
      if (today && i % 3 === 2) continue;
      const inAt = at(offset, 8 + Math.floor(rand() * 5), Math.floor(rand() * 60));
      const stillInside = today && i % 3 === 0;
      const outAt = stillInside ? null : new Date(new Date(inAt).getTime() + (1 + rand() * 4) * 3600e3).toISOString();
      attendance.push({ id: uid(), requestId: r.id, checkInAt: inAt, checkOutAt: outAt, staffId: pick(["s1", "s2", "s3"]), by: "Bambang Sutrisno" });
      audit.push({ id: uid(), at: inAt, user: "Bambang Sutrisno", action: "CHECK-IN", description: `Check-in ${r.ticket} (${v.name})` });
      if (outAt) audit.push({ id: uid(), at: outAt, user: "Bambang Sutrisno", action: "CHECK-OUT", description: `Check-out ${r.ticket} (${v.name})` });
    }
  }
  audit.sort((a, b) => b.at.localeCompare(a.at));
  return { version: VERSION, visitors, requests, attendance, users, audit, masters };
}

// ---------- persistence + subscription ----------
function load(): Db {
  try {
    const raw = localStorage.getItem(KEY);
    if (raw) {
      const db = JSON.parse(raw) as Db;
      if (db.version === VERSION) return db;
    }
  } catch { /* corrupt or blocked storage → reseed */ }
  return seed();
}

let db: Db = load();
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((l) => l());

function commit(next: Db) {
  db = next;
  try { localStorage.setItem(KEY, JSON.stringify(db)); } catch { /* quota: keep in memory */ }
  emit();
}

window.addEventListener("storage", (e) => {
  if (e.key === KEY) { db = load(); emit(); }
});

export function useDb() {
  return useSyncExternalStore((l) => (listeners.add(l), () => listeners.delete(l)), () => db);
}
export const getDb = () => db;

const log = (d: Db, user: string, action: string, description: string): AuditEvent[] =>
  [{ id: uid(), at: new Date().toISOString(), user, action, description }, ...d.audit];

// ---------- actions (each maps 1:1 to a future API endpoint) ----------
export const actions = {
  resetDemo() { localStorage.removeItem(KEY); commit(seed()); },

  register(input: Omit<Visitor, "id" | "createdAt"> & Omit<VisitRequest, "id" | "ticket" | "visitorId" | "status" | "createdAt">) {
    const d = db;
    const existing = d.visitors.find((v) => v.idType === input.idType && v.idNumber === input.idNumber);
    const visitor: Visitor = existing
      ? { ...existing, name: input.name, phone: input.phone, email: input.email, company: input.company, photo: input.photo ?? existing.photo }
      : { id: uid(), idType: input.idType, idNumber: input.idNumber, name: input.name, phone: input.phone, email: input.email, company: input.company, photo: input.photo, createdAt: new Date().toISOString() };
    let ticket = newTicket();
    while (d.requests.some((r) => r.ticket === ticket)) ticket = newTicket();
    const req: VisitRequest = {
      id: uid(), ticket, visitorId: visitor.id, company: input.company, purposeId: input.purposeId, floorId: input.floorId,
      startDate: input.startDate, endDate: input.endDate, details: input.details, docNumber: input.docNumber,
      status: "NEW", devices: input.devices, staffId: input.staffId, seksiPkl: input.seksiPkl, createdAt: new Date().toISOString(),
    };
    commit({
      ...d,
      visitors: existing ? d.visitors.map((v) => (v.id === visitor.id ? visitor : v)) : [visitor, ...d.visitors],
      requests: [req, ...d.requests],
      audit: log(d, "kiosk", "REGISTER", `Pendaftaran ${ticket} (${visitor.name})`),
    });
    return req;
  },

  findReturning(idType: IdType, idNumber: string) {
    return db.visitors.find((v) => v.idType === idType && v.idNumber === idNumber) ?? null;
  },

  decide(requestId: string, approve: boolean, user: string, reason?: string) {
    const d = db;
    const r = d.requests.find((x) => x.id === requestId)!;
    commit({
      ...d,
      requests: d.requests.map((x) => x.id === requestId
        ? { ...x, status: approve ? "APPROVED" : "REJECTED", decidedBy: user, decidedAt: new Date().toISOString(), rejectReason: approve ? undefined : reason }
        : x),
      audit: log(d, user, approve ? "APPROVE" : "REJECT", `${approve ? "Menyetujui" : "Menolak"} ${r.ticket}${reason ? ` — ${reason}` : ""}`),
    });
  },

  checkIn(requestId: string, staffId: string, user: string) {
    const d = db;
    const r = d.requests.find((x) => x.id === requestId)!;
    const v = d.visitors.find((x) => x.id === r.visitorId)!;
    commit({
      ...d,
      attendance: [{ id: uid(), requestId, checkInAt: new Date().toISOString(), checkOutAt: null, staffId, by: user }, ...d.attendance],
      audit: log(d, user, "CHECK-IN", `Check-in ${r.ticket} (${v.name})`),
    });
  },

  checkOut(attendanceId: string, user: string) {
    const d = db;
    const a = d.attendance.find((x) => x.id === attendanceId)!;
    const r = d.requests.find((x) => x.id === a.requestId)!;
    const v = d.visitors.find((x) => x.id === r.visitorId)!;
    commit({
      ...d,
      attendance: d.attendance.map((x) => (x.id === attendanceId ? { ...x, checkOutAt: new Date().toISOString() } : x)),
      audit: log(d, user, "CHECK-OUT", `Check-out ${r.ticket} (${v.name})`),
    });
  },

  saveVisitor(v: Visitor, user: string) {
    const d = db;
    const exists = d.visitors.some((x) => x.id === v.id);
    commit({
      ...d,
      visitors: exists ? d.visitors.map((x) => (x.id === v.id ? v : x)) : [v, ...d.visitors],
      audit: log(d, user, exists ? "UPDATE" : "CREATE", `${exists ? "Mengubah" : "Menambah"} pengunjung ${v.name}`),
    });
  },

  saveMaster(list: keyof Masters, item: MasterItem, user: string) {
    const d = db;
    const items = d.masters[list];
    const exists = items.some((x) => x.id === item.id);
    commit({
      ...d,
      masters: { ...d.masters, [list]: exists ? items.map((x) => (x.id === item.id ? item : x)) : [...items, item] },
      audit: log(d, user, exists ? "UPDATE" : "CREATE", `Master ${list}: ${item.label}${item.active ? "" : " (nonaktif)"}`),
    });
  },

  saveUser(u: User, user: string) {
    const d = db;
    const exists = d.users.some((x) => x.id === u.id);
    commit({
      ...d,
      users: exists ? d.users.map((x) => (x.id === u.id ? u : x)) : [...d.users, u],
      audit: log(d, user, exists ? "UPDATE" : "CREATE", `${exists ? "Mengubah" : "Menambah"} pengguna ${u.username}`),
    });
  },

  logExport(user: string, description: string) {
    const d = db;
    commit({ ...d, audit: log(d, user, "EXPORT", description) });
  },
};

// ---------- derived helpers ----------
export const today = () => new Date().toLocaleDateString("sv-SE");
export const isValidToday = (r: VisitRequest) => r.startDate <= today() && r.endDate >= today();
export const openAttendance = (d: Db, requestId: string) => d.attendance.find((a) => a.requestId === requestId && !a.checkOutAt) ?? null;
export const attendanceToday = (d: Db, requestId: string) =>
  d.attendance.filter((a) => a.requestId === requestId && new Date(a.checkInAt).toLocaleDateString("sv-SE") === today());
export const maskId = (n: string) => (n.length <= 6 ? n : `${n.slice(0, 4)} ${"•".repeat(Math.max(0, n.length - 8))} ${n.slice(-4)}`);
export const masterLabel = (items: MasterItem[], id: string | null) => items.find((x) => x.id === id)?.label ?? "–";
