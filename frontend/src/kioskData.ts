import { createContext, useContext } from "react";
import type { KioskOptions } from "./api/types";

/** Masters for the kiosk (floors, purposes, escorts, device lists, Seksi PKL), loaded from /kiosk/options. */
export const OptionsContext = createContext<KioskOptions | null>(null);

export function useOptions(): KioskOptions {
  const o = useContext(OptionsContext);
  if (!o) throw new Error("kiosk options not loaded");
  return o;
}

export const nameOf = (list: { id: number; name: string }[], id: string) =>
  list.find((x) => String(x.id) === id)?.name ?? "";
