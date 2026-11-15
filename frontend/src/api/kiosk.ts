import { request, tokens } from "./client";
import type { KioskOptions, OcrResult, PersonHit, Ref } from "./types";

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

export const readCard = (body: { id_type_id: number; source: "SCANNER" | "CAMERA"; images: string[]; ocr?: boolean }) =>
  request<OcrResult>("POST", "/kiosk/ocr", body, "kiosk");

export const companies = (q: string) => request<Ref[]>("GET", `/companies?q=${encodeURIComponent(q)}`, undefined, "kiosk");

/** Manual entry: the stored details for a typed ID number, as a scanned card would give (null: a new visitor).
 *  POST so the number never appears in a URL. */
export const lookupReturning = (id_type_id: number, id_number: string) =>
  request<OcrResult["returning"]>("POST", "/kiosk/returning", { id_type_id, id_number }, "kiosk");

/** Pendamping picker: visitor data by name (3+ characters) or a complete ID number; masked, at most 8. */
export const searchPeople = (q: string) => request<PersonHit[]>("GET", `/kiosk/people?q=${encodeURIComponent(q)}`, undefined, "kiosk");

export interface RegisterBody {
  id_type_id: number; id_number: string; name: string; phone: string; email: string; company: string;
  purpose_id: number; floor_id: number; start_date: string; end_date: string; details: string;
  document_number?: string | null; devices: { type: string; brand: string; purpose: string }[] | null;
  escort_visitor_id: number | null; seksi_staff_id: number | null; entry_mode: "SCAN" | "CAMERA" | "MANUAL";
  document_token: string; face_photo: string | null;
}
export const registerVisit = (body: RegisterBody) =>
  request<{ ticket_code: string }>("POST", "/kiosk/visits", body, "kiosk");
