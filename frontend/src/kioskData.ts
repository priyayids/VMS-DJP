import { createContext, useCallback, useContext } from "react";
import type { KioskOptions } from "./api/types";

/** Masters for the kiosk (floors, purposes, escorts, device lists, Seksi PERKASA), loaded from /kiosk/options. */
export const OptionsContext = createContext<KioskOptions | null>(null);

export function useOptions(): KioskOptions {
  const o = useContext(OptionsContext);
  if (!o) throw new Error("kiosk options not loaded");
  return o;
}

/** The id the API expects for one of the kiosk's identity-type codes. */
export function useIdTypeId(): (code: string) => number {
  const { id_types } = useOptions();
  return useCallback((code: string) => {  // stable, so screens can use it inside their own callbacks and effects
    const t = id_types.find((x) => x.code === code);
    if (!t) throw new Error(`unknown identity type ${code}`);
    return t.id;
  }, [id_types]);
}

export const nameOf = (list: { id: number; name: string }[], id: string) =>
  list.find((x) => String(x.id) === id)?.name ?? "";
