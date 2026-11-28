// The scanner agent on this kiosk PC (agent/). Plain HTTP on 127.0.0.1; no credentials involved.
const AGENT = import.meta.env.VITE_AGENT_URL ?? "http://127.0.0.1:8765";

export type AgentState = "connected" | "disconnected" | "busy" | "unreachable";
export type ScanReason = "scanner_off" | "no_card" | "busy" | "scan_failed" | "cancelled" | "unreachable";

export class ScanError extends Error {
  constructor(public reason: ScanReason) {
    super(reason);
  }
}

// mode "button": Windows kiosk whose agent falls back to the scanner's own button (agent/vms_agent/driver_windows.py).
export async function agentStatus(): Promise<{ state: AgentState; button: boolean }> {
  try {
    const res = await fetch(`${AGENT}/status`, { signal: AbortSignal.timeout(1500) });
    const body = await res.json();
    return { state: (body.state as AgentState) ?? "unreachable", button: body.mode === "button" };
  } catch {
    return { state: "unreachable", button: false };
  }
}

/** Waits for a card (up to `timeout` s) and returns both faces as base64 JPEG. */
export async function scanCard(timeout = 60, signal?: AbortSignal): Promise<string[]> {
  let res: Response;
  try {
    res = await fetch(`${AGENT}/scan`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ timeout }),
      signal,
    });
  } catch {
    throw new ScanError(signal?.aborted ? "cancelled" : "unreachable");
  }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new ScanError(body?.detail?.reason ?? "scan_failed");
  return body.faces as string[];
}

export function cancelScan(): void {
  fetch(`${AGENT}/cancel`, { method: "POST", keepalive: true }).catch(() => undefined);
}
