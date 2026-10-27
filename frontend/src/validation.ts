import type { Draft } from "./types";

// Error values are i18n keys. Rules mirror legacy djp.js (all fields required except docNumber).
export type Errors = Partial<Record<string, string>>;

const digits = (s: string) => s.replace(/\D/g, "");

export function idNumberError(d: Draft): string | undefined {
  const v = d.idNumber.trim();
  if (!v) return "err.required";
  if (d.idType === "KTP" && !/^\d{16}$/.test(digits(v))) return "err.nik";
  if (d.idType === "SIM" && !/^\d{14,16}$/.test(digits(v))) return "err.sim";
  if (d.idType === "NIP" && !/^\d{18}$/.test(digits(v))) return "err.nip";
  if (d.idType === "PASPOR" && !/^[A-Z0-9]{6,9}$/i.test(v)) return "err.passport";
  if (d.idType === "LAINNYA" && !/^[A-Z0-9-]{3,30}$/i.test(v.replace(/\s/g, ""))) return "err.other";
  return undefined;
}

export function personalErrors(d: Draft): Errors {
  const e: Errors = {};
  if (d.name.trim().length < 3) e.name = "err.name";
  const id = idNumberError(d);
  if (id) e.idNumber = id;
  if (!d.keepContact) {
    if (!/^08\d{7,12}$/.test(digits(d.phone).replace(/^62/, "0"))) e.phone = "err.phone";
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(d.email.trim())) e.email = "err.email";
  }
  if (!d.company.trim()) e.company = "err.required";
  return e;
}

export function visitErrors(d: Draft): Errors {
  const e: Errors = {};
  if (!d.purposeId) e.purposeId = "err.pick";
  if (!d.floorId) e.floorId = "err.pick";
  if (d.multiDay && (!d.endDate || d.endDate < d.startDate)) e.endDate = "err.dates";
  if (!d.details.trim()) e.details = "err.required";
  return e;
}

const filled = (v: string) => v.trim().length > 0;

export function deviceErrors(d: Draft): Errors {
  const e: Errors = {};
  if (d.bringsDevices === null) e.bringsDevices = "err.pick";
  if (!d.bringsDevices) return e;
  if (!d.staffId) e.staffId = "err.pick";
  if (!d.seksiPkl) e.seksiPkl = "err.pick";
  d.devices.forEach((r, i) => {
    (["type", "brand", "purpose"] as const).forEach((k) => {
      if (!filled(r[k])) e[`dev.${i}.${k}`] = "err.required";
    });
  });
  return e;
}

export const hasErrors = (e: Errors) => Object.keys(e).length > 0;
