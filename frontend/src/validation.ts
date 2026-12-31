import type { Draft } from "./types";

// Error values are i18n keys. Rules mirror legacy djp.js (all fields required except docNumber).
export type Errors = Partial<Record<string, string>>;

const digits = (s: string) => s.replace(/\D/g, "");

/** Max characters per kiosk field; the server enforces the same (RegisterIn in backend/app/visits/service.py).
 *  A limit only caps the length: anything shorter that passes its rule below is accepted. */
export const MAX = {
  name: 100,
  phone: 14, // 08 + 7..12 digits, after cleanPhone
  email: 100,
  company: 100,
  details: 500,
  docNumber: 50,
  deviceType: 50,
  deviceBrand: 50,
  devicePurpose: 100,
} as const;

/** Phone as typed or pasted -> one form: digits only, +62/62 -> 0, capped at MAX.phone (same as normalize_phone on
 *  the server). Applied while typing, so the field can never hold more than the rule accepts. */
export const cleanPhone = (raw: string) => {
  const d = digits(raw);
  return (d.startsWith("62") ? "0" + d.slice(2) : d).slice(0, MAX.phone);
};

/** Characters each ID type accepts, applied while typing (lengths: ID_MAX). */
export const cleanIdNumber = (type: string | null, raw: string) =>
  type === "KTP" || type === "SIM" || type === "NIP" ? digits(raw)
  : type === "PASPOR" ? raw.toUpperCase().replace(/[^A-Z0-9]/g, "")
  : raw.toUpperCase().replace(/[^A-Z0-9 -]/g, "");
/** The same cleaning driven by the server's rule data (admin forms, which do not know the type codes). */
export const cleanByCharset = (charset: "digits" | "alnum" | "alnum_dash", raw: string) =>
  charset === "digits" ? digits(raw)
  : charset === "alnum" ? raw.toUpperCase().replace(/[^A-Z0-9]/g, "")
  : raw.toUpperCase().replace(/[^A-Z0-9 -]/g, "");
export const ID_MAX: Record<string, number> = { KTP: 16, SIM: 16, NIP: 18, PASPOR: 9, LAINNYA: 30 };

export function idNumberError(d: Draft): string | undefined {
  const v = d.idNumber.trim();
  if (!v) return "err.required";
  if (d.idType === "KTP" && !/^\d{16}$/.test(digits(v))) return "err.nik";
  if (d.idType === "SIM" && !/^\d{14,16}$/.test(digits(v))) return "err.sim";
  if (d.idType === "NIP" && !/^\d{5,18}$/.test(digits(v))) return "err.nip";
  if (d.idType === "PASPOR" && !/^[A-Z0-9]{5,9}$/i.test(v)) return "err.passport";
  if (d.idType === "LAINNYA" && !/^[A-Z0-9-]{5,30}$/i.test(v.replace(/\s/g, ""))) return "err.other";
  return undefined;
}

export function personalErrors(d: Draft): Errors {
  const e: Errors = {};
  if (d.name.trim().length < 3) e.name = "err.name";
  const id = idNumberError(d);
  if (id) e.idNumber = id;
  if (!/^08\d{7,12}$/.test(cleanPhone(d.phone))) e.phone = "err.phone";
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(d.email.trim())) e.email = "err.email";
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
  if (!d.escort) e.escort = "err.pickPerson";
  if (!d.seksiPkl) e.seksiPkl = "err.pick";
  d.devices.forEach((r, i) => {
    (["type", "brand", "purpose"] as const).forEach((k) => {
      if (!filled(r[k])) e[`dev.${i}.${k}`] = "err.required";
    });
  });
  return e;
}

export const hasErrors = (e: Errors) => Object.keys(e).length > 0;
