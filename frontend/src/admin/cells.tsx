// The only way a table renders a value. Every column uses exactly one of these; tables never style cells themselves.
// Number and date columns also set `align: "right"` on their Column so the header lines up.
import type { Presence } from "../api/types";
import { activity, PRESENCE, STATUS, type StatusCode } from "./labels";
import { companyName, personName } from "./format";
import { Badge, fmtAgo, fmtDate, fmtDateTime, fmtRange, fmtTime } from "./ui";

type Text = string | null | undefined;
const blank = (v: Text): v is null | undefined | "" => v == null || v.trim() === "";
const shape = (v: string, kind?: "person" | "company") => (kind === "person" ? personName(v) : kind === "company" ? companyName(v) : v);

export const EmptyCell = () => <span className="c-empty" aria-label="Tidak ada">—</span>;

/**
 * Plain text, truncated with the full value in a tooltip. `mono` for codes such as tickets and ID numbers.
 * `wrap` for a sentence in the last column, where the row can grow instead of cutting the text.
 */
export function TextCell({ value, kind, mono, wrap }: { value: Text; kind?: "person" | "company"; mono?: boolean; wrap?: boolean }) {
  if (blank(value)) return <EmptyCell />;
  const v = shape(value, kind);
  return <span className={`c-text${mono ? " mono" : ""}${wrap ? " wrap" : ""}`} title={wrap ? undefined : v}>{v}</span>;
}

/** A person or organisation with one line of secondary info. A photo only if one exists; never initials. */
export function EntityCell({ name, kind = "person", sub, subKind, photo }: { name: string; kind?: "person" | "company"; sub?: Text; subKind?: "person" | "company"; photo?: string | null }) {
  return (
    <span className="c-entity">
      {photo && <img src={photo} alt="" />}
      <span>
        <b title={shape(name, kind)}>{shape(name, kind)}</b>
        <small>{blank(sub) ? <EmptyCell /> : shape(sub, subKind)}</small>
      </span>
    </span>
  );
}

/** Settled states: a dot and plain text. States that need someone to act: a soft badge. */
export function StatusCell({ status }: { status: StatusCode }) {
  const s = STATUS[status];
  if (s.attention) return <Badge tone={s.tone}>{s.label}</Badge>;
  return <span className="c-status"><i className={`c-dot ${s.tone}`} aria-hidden />{s.label}</span>;
}

/** Check-in state of a visit; a settled fact, so a dot rather than a badge. */
export function PresenceCell({ presence }: { presence: Presence }) {
  const p = PRESENCE[presence];
  return <span className="c-status"><i className={`c-dot ${p.tone}`} aria-hidden />{p.label}</span>;
}

/** Audit-log action: muted icon and a readable label; sensitive actions in the warning colour. */
export function EventCell({ code }: { code: string }) {
  const a = activity(code);
  return (
    <span className={`c-event${a.sensitivity === "sensitive" ? " sensitive" : ""}`}>
      <a.icon size={14} aria-hidden />
      {a.label}
    </span>
  );
}

/**
 * One format app-wide: "29 Okt 2026, 09:08". `relative` where recency matters (absolute time in the tooltip).
 * `empty` replaces the dash when a missing value has a meaning ("Belum keluar").
 */
export function DateCell({ value, to, mode = "datetime", empty, attention }: {
  value: Text; to?: string; mode?: "datetime" | "date" | "time" | "relative"; empty?: string; attention?: string;
}) {
  if (blank(value)) return empty ? <span className="c-num c-muted">{empty}</span> : <EmptyCell />;
  const text = to ? fmtRange(value, to)
    : mode === "date" ? fmtDate(value)
    : mode === "time" ? fmtTime(value)
    : mode === "relative" ? fmtAgo(value)
    : fmtDateTime(value);
  // attention: a reason this time needs a look (e.g. checked in on an earlier day), shown as the tooltip
  return <span className={`c-num${attention ? " warning" : ""}`} title={attention ?? (mode === "relative" || mode === "time" ? fmtDateTime(value) : undefined)}>{text}</span>;
}

/** Counts and durations: right-aligned, tabular figures, id-ID grouping. */
export function NumberCell({ value }: { value: number | string | null | undefined }) {
  if (value == null || value === "") return <EmptyCell />;
  return <span className="c-num">{typeof value === "number" ? value.toLocaleString("id-ID") : value}</span>;
}
