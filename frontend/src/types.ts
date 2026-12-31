import type { OcrResult, PersonHit } from "./api/types";

export type IdType = "KTP" | "SIM" | "NIP" | "PASPOR" | "LAINNYA";
export type EntryMode = "SCAN" | "CAMERA" | "MANUAL" | "BUILDING"; // BUILDING: Kartu Visitor, data from the building-floor VMS

export interface DeviceRow {
  type: string;
  brand: string;
  purpose: string;
}

export interface Draft {
  idType: IdType | null;
  idNumber: string;
  name: string;
  phone: string;
  email: string;
  company: string;
  photo: string | null;
  purposeId: string;
  floorId: string;
  multiDay: boolean;
  startDate: string; // yyyy-mm-dd
  endDate: string;
  details: string;
  docNumber: string;
  bringsDevices: boolean | null;
  devices: DeviceRow[];
  escort: PersonHit | null; // the pendamping, picked from visitor data
  seksiPkl: string;
  // from /kiosk/ocr: the ID image token (required to register), how it was captured, and how sure the reading is
  documentToken: string | null;
  cardPhoto: string | null; // data URL of the image behind documentToken, shown on the photo step
  entryMode: EntryMode;
  ocrConfidence: Record<string, number>;
  ocrWarnings: string[];
  returning: OcrResult["returning"];
}

export interface Option {
  id: string;
  label: string;
  hint?: string;
}

export type Screen =
  | "saver"
  | "idType"
  | "scan"
  | "badge"
  | "personal"
  | "photo"
  | "visit"
  | "devices"
  | "review"
  | "ticket";

export const today = () => new Date().toLocaleDateString("sv-SE"); // yyyy-mm-dd in local time

export const emptyDevice = (): DeviceRow => ({ type: "", brand: "", purpose: "" });

/** "BUDI CONTOH" -> "Budi", for the welcome-back greeting. */
export const firstName = (full: string) => {
  const w = full.trim().split(/\s+/)[0] ?? "";
  return w.charAt(0) + w.slice(1).toLowerCase();
};

export const emptyDraft = (): Draft => ({
  idType: null,
  idNumber: "",
  name: "",
  phone: "",
  email: "",
  company: "",
  photo: null,
  purposeId: "",
  floorId: "",
  multiDay: false,
  startDate: today(),
  endDate: today(),
  details: "",
  docNumber: "",
  bringsDevices: null,
  devices: [emptyDevice()],
  escort: null,
  seksiPkl: "",
  documentToken: null,
  cardPhoto: null,
  entryMode: "SCAN",
  ocrConfidence: {},
  ocrWarnings: [],
  returning: null,
});
