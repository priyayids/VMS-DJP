// Every code the admin shows to people goes through a map here; raw enum strings never reach the screen.
import {
  CircleCheck, CircleX, Download, DoorClosed, DoorOpen, Eye, IdCard, LogIn, Pencil, Plus, ShieldAlert, Trash2, UserPlus,
  UserSearch, Activity as Unknown, type LucideIcon,
} from "lucide-react";
import type { IdType, Status } from "../api/types";

export type Tone = "neutral" | "success" | "warning" | "danger" | "info";

/** "VIEW_ID_IMAGE" -> "View Id Image": the fallback for a code added later without a label. */
export function humanize(code: string): string {
  if (import.meta.env.DEV) console.warn(`[labels] no label for code "${code}"`);
  return code.toLowerCase().replace(/[_.\-]+/g, " ").replace(/\b\p{L}/gu, (c) => c.toUpperCase());
}

// Sensitive: personal ID data is seen, data leaves the system, or something is deleted.
interface Activity { label: string; icon: LucideIcon; sensitivity: "normal" | "sensitive" }
const ACTIVITY: Record<string, Activity> = {
  LOGIN: { label: "Login", icon: LogIn, sensitivity: "normal" },
  LOGIN_FAILED: { label: "Login gagal", icon: ShieldAlert, sensitivity: "normal" },
  EXPORT: { label: "Ekspor data", icon: Download, sensitivity: "sensitive" },
  APPROVE: { label: "Menyetujui kunjungan", icon: CircleCheck, sensitivity: "normal" },
  REJECT: { label: "Menolak kunjungan", icon: CircleX, sensitivity: "normal" },
  REGISTER: { label: "Registrasi pengunjung", icon: UserPlus, sensitivity: "normal" },
  "CHECK-IN": { label: "Check-in", icon: DoorOpen, sensitivity: "normal" },
  "CHECK-OUT": { label: "Check-out", icon: DoorClosed, sensitivity: "normal" },
  CREATE: { label: "Menambah data", icon: Plus, sensitivity: "normal" },
  UPDATE: { label: "Memperbarui data", icon: Pencil, sensitivity: "normal" },
  DELETE: { label: "Menghapus data", icon: Trash2, sensitivity: "sensitive" },
  VIEW_ID: { label: "Melihat data identitas", icon: Eye, sensitivity: "sensitive" },
  VIEW_ID_IMAGE: { label: "Melihat foto identitas", icon: IdCard, sensitivity: "sensitive" },
  KIOSK_RETURNING_LOOKUP: { label: "Cek pengunjung lama (kiosk)", icon: UserSearch, sensitivity: "sensitive" },
};
export const ACTIVITY_CODES = Object.keys(ACTIVITY);
export const activity = (code: string): Activity =>
  ACTIVITY[code] ?? { label: humanize(code), icon: Unknown, sensitivity: "normal" };

// attention: the state needs someone to act, so it gets a soft badge; settled states get a quiet dot.
export type StatusCode = Status | "ACTIVE" | "INACTIVE" | "NEEDS_REVIEW";
export const STATUS: Record<StatusCode, { label: string; tone: Tone; attention: boolean }> = {
  APPROVED: { label: "Disetujui", tone: "success", attention: false },
  CANCELLED: { label: "Dibatalkan", tone: "neutral", attention: false },
  PENDING: { label: "Menunggu", tone: "warning", attention: true },
  REJECTED: { label: "Ditolak", tone: "danger", attention: true },
  ACTIVE: { label: "Aktif", tone: "success", attention: false },
  INACTIVE: { label: "Nonaktif", tone: "neutral", attention: false },
  NEEDS_REVIEW: { label: "Perlu ditinjau", tone: "warning", attention: true },
};

export const ID_LABEL: Record<IdType, string> = { KTP: "KTP", SIM: "SIM", NIP: "NIP", PASPOR: "Paspor", LAINNYA: "Lainnya" };
// Mirrors backend app/visitors/validation.py ID_FORMAT.
export const ID_FORMAT: Record<IdType, string> = {
  KTP: "NIK 16 digit angka", SIM: "14–16 digit angka", NIP: "18 digit angka", PASPOR: "6–9 huruf atau angka",
  LAINNYA: "3–30 huruf, angka, atau tanda hubung",
};
export const idLabel = (t: string) => ID_LABEL[t as IdType] ?? humanize(t);

export const ROLE_LABEL: Record<string, string> = { SUPER_ADMIN: "Super Administrator", SEKSI_PKL: "Seksi PKL", SECURITY: "Security" };
export const roleLabel = (code: string) => ROLE_LABEL[code] ?? humanize(code);
