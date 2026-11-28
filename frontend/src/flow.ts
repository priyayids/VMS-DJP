import { createContext, useContext } from "react";
import type { Draft, Screen } from "./types";

export interface Flow {
  draft: Draft;
  update: (patch: Partial<Draft>) => void;
  go: (s: Screen) => void;
  next: () => void;
  back: () => void;
  reset: () => void;
  fromReview: boolean;
  ocrFilled: boolean;
  setOcrFilled: (v: boolean) => void;
  returningName: string | null;
  setReturningName: (v: string | null) => void;
  ticket: string | null;
  setTicket: (v: string) => void;
}

export const FlowContext = createContext<Flow>(null!);
export const useFlow = () => useContext(FlowContext);

export const ORDER: Screen[] = ["idType", "scan", "personal", "photo", "visit", "devices", "review"];

// [progress group, fill of that group's bar]
export const PROGRESS: Partial<Record<Screen, [number, number]>> = {
  idType: [0, 0.45],
  scan: [0, 0.9],
  badge: [0, 0.9],
  personal: [1, 0.45],
  photo: [1, 0.9],
  visit: [2, 0.45],
  devices: [2, 0.9],
  review: [3, 0.6],
  ticket: [4, 0], // every step done: the progress bar itself says "complete"
};
