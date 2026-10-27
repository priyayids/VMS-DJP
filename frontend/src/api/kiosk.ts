import { request, tokens } from "./client";
import type { IdType, KioskOptions, OcrResult, Ref } from "./types";

/** A kiosk PC is enrolled once by opening `/?kiosk_token=…`; the token is kept and removed from the address bar. */
export function bootstrapKioskToken(): void {
  const params = new URLSearchParams(location.search);
  const token = params.get("kiosk_token");
  if (!token) return;
  tokens.setKiosk(token);
  params.delete("kiosk_token");
  history.replaceState(null, "", location.pathname + (params.size ? `?${params}` : ""));
}

export const kioskEnrolled = () => Boolean(tokens.kiosk());

export const kioskOptions = () => request<KioskOptions>("GET", "/kiosk/options", undefined, "kiosk");

export const readCard = (body: { id_type: IdType; source: "SCANNER" | "CAMERA"; images: string[]; ocr?: boolean }) =>
  request<OcrResult>("POST", "/kiosk/ocr", body, "kiosk");

export const companies = (q: string) => request<Ref[]>("GET", `/companies?q=${encodeURIComponent(q)}`, undefined, "kiosk");

export interface RegisterBody {
  id_type: IdType; id_number: string; name: string; phone?: string; email?: string; keep_contact: boolean; company: string;
  purpose_id: number; floor_id: number; start_date: string; end_date: string; details: string;
  document_number?: string | null; devices: { type: string; brand: string; purpose: string }[] | null;
  escort_staff_id: number | null; seksi_pkl_user_id: number | null; entry_mode: "SCAN" | "CAMERA" | "MANUAL";
  document_token: string; face_photo: string | null;
}
export const registerVisit = (body: RegisterBody) =>
  request<{ ticket_code: string }>("POST", "/kiosk/visits", body, "kiosk");
