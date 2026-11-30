// Every code the admin shows to people goes through a map here; raw enum strings never reach the screen.
import {
  CircleCheck, CircleX, Download, DoorClosed, DoorOpen, Eye, IdCard, LogIn, Pencil, Plus, ShieldAlert, Trash2, UserPlus,
  UserSearch, Activity as Unknown, type LucideIcon,
  KeyRound,
} from "lucide-react";
import type { Presence, Status } from "../api/types";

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
  KIOSK_BUILDING_LOOKUP: { label: "Cek Kartu Visitor gedung (kiosk)", icon: UserSearch, sensitivity: "sensitive" },
  KIOSK_CREATE: { label: "Membuat kiosk token", icon: KeyRound, sensitivity: "sensitive" },
  KIOSK_UPDATE: { label: "Mengubah kiosk token", icon: KeyRound, sensitivity: "normal" },
  KIOSK_DELETE: { label: "Menghapus kiosk token", icon: Trash2, sensitivity: "sensitive" },
  API_KEY_CREATE: { label: "Membuat API key", icon: KeyRound, sensitivity: "sensitive" },
  API_KEY_UPDATE: { label: "Mengubah API key", icon: KeyRound, sensitivity: "normal" },
  API_KEY_DELETE: { label: "Menghapus API key", icon: Trash2, sensitivity: "sensitive" },
  BUILDING_SETTINGS_UPDATE: { label: "Mengubah pengaturan Kartu Visitor", icon: KeyRound, sensitivity: "sensitive" },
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

// Whether an approved visitor has come in yet: never, inside now, or came and left.
export const PRESENCE: Record<Presence, { label: string; tone: Tone }> = {
  NONE: { label: "Belum check-in", tone: "neutral" },
  IN: { label: "Check-in", tone: "info" },
  OUT: { label: "Check-out", tone: "success" },
};


export const ROLE_LABEL: Record<string, string> = { SUPER_ADMIN: "Super Administrator", SEKSI_PKL: "Seksi PERKASA", SECURITY: "Security" };
export const roleLabel = (code: string) => ROLE_LABEL[code] ?? humanize(code);
