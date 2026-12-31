import { request, tokens } from "./client";
import type { KioskOptions, OcrResult, PersonHit, Ref } from "./types";
import type { EntryMode } from "../types";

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

export interface BuildingCard {
  lobby_name: string; // the name the building lobby registered: what the visitor confirms
  name: string; id_type_id: number; id_number: string; phone: string | null; company: string | null;
  document_token: string | null; // their ID card image; null: the card is photographed here
  face_photo: string | null; // data URL of their webcam photo (a visitor new to us)
  card_photo: string | null; // data URL of the image behind document_token
  returning: OcrResult["returning"]; // known to us by that ID number: our data wins
}
/** Kartu Visitor: today's open visit on this visitor code in the building-floor VMS (404 badge_not_found). */
export const buildingCard = (number: string) => request<BuildingCard>("POST", "/kiosk/building-card", { number }, "kiosk");

export interface RegisterBody {
  id_type_id: number; id_number: string; name: string; phone: string; email: string; company: string;
  purpose_id: number; floor_id: number; start_date: string; end_date: string; details: string;
  document_number?: string | null; devices: { type: string; brand: string; purpose: string }[] | null;
  escort_visitor_id: number | null; seksi_staff_id: number | null; entry_mode: EntryMode;
  document_token: string | null; // null only when the visitor's ID card is already on file
  face_photo: string | null;
}
export const registerVisit = (body: RegisterBody) =>
  request<{ ticket_code: string }>("POST", "/kiosk/visits", body, "kiosk");
