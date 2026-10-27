// PROTOTYPE ONLY: kiosk-facing calls, backed by the shared in-browser store until the Spring Boot API exists.
import type { Draft, IdType, Option } from "../types";
import { actions, getDb, type MasterItem } from "./store";

const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));
const active = (items: MasterItem[]): Option[] => items.filter((i) => i.active).map(({ id, label, hint }) => ({ id, label, hint }));

export const purposes = () => active(getDb().masters.purposes);
export const floors = () => active(getDb().masters.floors);
export const staff = () => active(getDb().masters.staff);
export const seksiPkl = (): Option[] =>
  getDb().users.filter((u) => u.role === "SEKSI_PKL" && u.active).map((u) => ({ id: u.name, label: u.name }));
export const deviceTypes = () => active(getDb().masters.deviceTypes).map((o) => o.label);
export const deviceBrands = () => active(getDb().masters.deviceBrands).map((o) => o.label);

export interface OcrResult {
  name: string;
  idNumber: string;
  returning?: { phone: string; email: string; company: string };
}

const samples: Record<IdType, OcrResult> = {
  KTP: { name: "BUDI SANTOSO", idNumber: "3174012345670001" },
  // Deliberately one digit short so the "please check" correction path is visible.
  SIM: { name: "SITI RAHMAWATI", idNumber: "1234567890123" },
  PASPOR: { name: "JOHN MILLER", idNumber: "X1234567" },
  NIP: { name: "AGUS PRATAMA", idNumber: "198702112010011002" },
  LAINNYA: { name: "TAMU", idNumber: "ABC123" },
};

export async function readCard(idType: IdType, succeed: boolean): Promise<OcrResult> {
  await wait(1800);
  if (!succeed) throw new Error("ocr_failed");
  const s = samples[idType];
  const known = actions.findReturning(idType, s.idNumber);
  return known ? { ...s, returning: { phone: known.phone, email: known.email, company: known.company } } : s;
}

export async function submitVisit(d: Draft): Promise<{ ticket: string }> {
  await wait(1200);
  const req = actions.register({
    idType: d.idType!, idNumber: d.idNumber, name: d.name, phone: d.phone, email: d.email, company: d.company, photo: d.photo,
    purposeId: d.purposeId, floorId: d.floorId, startDate: d.startDate, endDate: d.multiDay ? d.endDate : d.startDate,
    details: d.details, docNumber: d.docNumber,
    devices: d.bringsDevices ? d.devices : null,
    staffId: d.bringsDevices ? d.staffId : null,
    seksiPkl: d.bringsDevices ? d.seksiPkl : null,
  });
  return { ticket: req.ticket };
}
