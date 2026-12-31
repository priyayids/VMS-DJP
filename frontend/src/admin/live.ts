import { tokens } from "../api/client";

// One live stream per admin tab (GET /api/v1/events, Server-Sent Events). The server only says "visits changed";
// subscribed lists then reload through the normal API. fetch, not EventSource: EventSource can't send the token.
const listeners = new Set<() => void>();
let stream: AbortController | null = null;
let pending: ReturnType<typeof setTimeout> | undefined;

// One reload for a burst of changes (an approval writes the visit and its attendance).
const changed = () => {
  clearTimeout(pending);
  pending = setTimeout(() => listeners.forEach((fn) => fn()), 300);
};

async function run(ctl: AbortController) {
  let wait = 3000; // doubles while the server keeps refusing (up to a minute), so a broken stream doesn't flood its log
  while (!ctl.signal.aborted) {
    try {
      const res = await fetch("/api/v1/events", { headers: { Authorization: `Bearer ${tokens.staff()}` }, signal: ctl.signal });
      if (res.status === 401) return; // signed out: the next login subscribes again
      if (res.ok && res.body) {
        const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
        let buf = "";
        for (;;) {
          const { value, done } = await reader.read();
          if (done) break;
          buf += value;
          for (let i = buf.indexOf("\n\n"); i >= 0; i = buf.indexOf("\n\n")) {
            const msg = buf.slice(0, i);
            buf = buf.slice(i + 2);
            // "ready" too: after a reconnect, catch up on whatever changed while the stream was down
            if (msg.startsWith("event: ready")) wait = 3000;
            if (msg.startsWith("data:") || msg.startsWith("event: ready")) changed();
          }
        }
      }
    } catch {
      // network drop or abort: retry below unless aborted
    }
    await new Promise((r) => setTimeout(r, wait));
    wait = Math.min(wait * 2, 60_000);
  }
}

/** Calls `fn` whenever visits or attendance change on the server. Returns the unsubscribe. */
export function subscribeLive(fn: () => void): () => void {
  listeners.add(fn);
  if (!stream) run((stream = new AbortController()));
  return () => {
    listeners.delete(fn);
    if (listeners.size === 0) {
      stream?.abort(); // last list closed (or signed out): drop the connection
      stream = null;
    }
  };
}
