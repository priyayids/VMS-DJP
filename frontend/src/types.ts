export type IdType = "KTP" | "SIM" | "PASPOR";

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
  staffId: string;
  seksiPkl: string;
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
  | "personal"
  | "photo"
  | "visit"
  | "devices"
  | "review"
  | "ticket";

export const today = () => new Date().toLocaleDateString("sv-SE"); // yyyy-mm-dd in local time

export const emptyDevice = (): DeviceRow => ({ type: "", brand: "", purpose: "" });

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
  staffId: "",
  seksiPkl: "",
});
