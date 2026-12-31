import { useContext, useEffect, useId, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Check, ChevronLeft, ChevronRight, Loader2, Search, X } from "lucide-react";
import { LangContext, useT, type Lang } from "./i18n";
import { PROGRESS, useFlow } from "./flow";
import type { PersonHit } from "./api/types";
import type { Screen } from "./types";

export function LangToggle() {
  const { lang, setLang } = useContext(LangContext);
  return (
    <div className="lang" role="group" aria-label="Bahasa / Language" onClick={(e) => e.stopPropagation()}>
      {(["id", "en"] as Lang[]).map((l) => (
        <button key={l} className={l === lang ? "on" : ""} aria-pressed={l === lang} onClick={() => setLang(l)}>
          {l.toUpperCase()}
        </button>
      ))}
    </div>
  );
}

const STEP_KEYS = ["step.identity", "step.personal", "step.visit", "step.confirm"];

function Steps({ screen }: { screen: Screen }) {
  const t = useT();
  const [group, fill] = PROGRESS[screen] ?? [0, 0];
  return (
    <ol className="steps">
      {STEP_KEYS.map((k, i) => {
        const state = i < group ? "done" : i === group ? "now" : "";
        return (
          <li key={k} className={state} aria-current={i === group ? "step" : undefined}>
            <span className="bar">
              <span style={{ width: `${i < group ? 100 : i === group ? fill * 100 : 0}%` }} />
            </span>
            {t(k)}
          </li>
        );
      })}
    </ol>
  );
}

export function Shell({
  screen,
  title,
  sub,
  children,
  footer,
}: {
  screen: Screen;
  title: string;
  sub?: string;
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <div className="shell">
      <header className="head">
        <div className="row">
          <img src="/logo-djp.png" alt="Kementerian Keuangan · Direktorat Jenderal Pajak" className="logo-sm" />
          <LangToggle />
        </div>
        <Steps screen={screen} />
      </header>
      <main className="body">
        <h1 className="title">{title}</h1>
        {sub && <p className="sub">{sub}</p>}
        {children}
      </main>
      {footer && <footer className="foot">{footer}</footer>}
    </div>
  );
}

export function NavFooter({
  onNext,
  onBack,
  nextLabel,
  busy,
  hideNext,
}: {
  onNext?: () => void;
  onBack?: () => void; // a step inside the screen; default: the previous screen
  nextLabel?: string;
  busy?: boolean;
  hideNext?: boolean;
}) {
  const t = useT();
  const { back, fromReview, reset } = useFlow();
  const [asking, setAsking] = useState(false);
  return (
    <>
      <button className="btn ghost" onClick={onBack ?? back} disabled={busy}>
        <ChevronLeft size={36} /> {t("nav.back")}
      </button>
      {!hideNext && (
        <button className="btn primary" onClick={onNext} disabled={busy} aria-busy={busy}>
          {busy ? <Loader2 className="spin" size={36} /> : null}
          {nextLabel ?? (fromReview ? t("nav.toReview") : t("nav.next"))}
          {!busy && <ChevronRight size={36} />}
        </button>
      )}
      {/* Leaves the whole form at once; Back above is one step back */}
      <button className="btn ghost foot-cancel" onClick={() => setAsking(true)} disabled={busy}>
        <X size={32} /> {t("nav.cancel")}
      </button>
      {asking && createPortal(
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="cancel-title">
          <div className="modal">
            <h2 id="cancel-title">{t("cancel.title")}</h2>
            <p>{t("cancel.sub")}</p>
            <div className="modal-actions">
              <button className="btn ghost" onClick={reset}>{t("cancel.yes")}</button>
              <button className="btn primary" onClick={() => setAsking(false)} autoFocus>{t("cancel.no")}</button>
            </div>
          </div>
        </div>,
        document.querySelector(".stage") ?? document.body,
      )}
    </>
  );
}

export function Field({
  label,
  badge,
  error,
  required,
  count,
  children,
}: {
  label: string;
  badge?: string;
  required?: boolean;
  error?: string;
  count?: { used: number; max: number }; // long free text: shows "85/500" so the limit never surprises
  children: ReactNode;
}) {
  const t = useT();
  return (
    <label className={`field${error ? " invalid" : ""}`}>
      <span className="field-label">
        <span>
          {label}
          {required && <Req />}
        </span>
        {badge && <span className="badge">{badge}</span>}
        {count && <span className={`field-count${count.used >= count.max ? " full" : ""}`} aria-live="polite">{count.used}/{count.max}</span>}
      </span>
      {children}
      {error && <span className="field-error" role="alert">{t(error)}</span>}
    </label>
  );
}

export const Req = () => <span className="req">*</span>;

const PANEL_MAX = 640; // px on the 1080×1920 canvas; about 7 rows
const GAP = 10; // between the field and its list

/** A list that belongs to a field (dropdown, suggestions, search results). A native popup is drawn outside the scaled
 *  1080×1920 canvas at desktop size, so the list is portalled to the top of the canvas (.stage) and placed under the
 *  field, or above it when there is no room below; nothing on the page can paint over it. `dim`: grey out the page
 *  (a pick-one list); typing fields stay usable instead and close on a tap elsewhere. */
function useFieldList(dim: boolean) {
  const [place, setPlace] = useState<{ stage: HTMLElement; style: CSSProperties } | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const isOpen = place !== null;
  const close = () => setPlace(null);

  useEffect(() => {
    if (!isOpen) return;
    list.current?.querySelector("[aria-selected=true]")?.scrollIntoView({ block: "nearest" });
    const esc = (e: KeyboardEvent) => e.key === "Escape" && close();
    const away = (e: PointerEvent) => !box.current?.contains(e.target as Node) && !list.current?.contains(e.target as Node) && close();
    const scroller = box.current?.closest(".body"); // the list is placed once: close it rather than let it drift
    const from = scroller?.scrollTop ?? 0;
    const moved = () => scroller && Math.abs(scroller.scrollTop - from) > 40 && close(); // not a focus nudge
    document.addEventListener("keydown", esc);
    if (!dim) document.addEventListener("pointerdown", away);
    scroller?.addEventListener("scroll", moved);
    return () => {
      document.removeEventListener("keydown", esc);
      document.removeEventListener("pointerdown", away);
      scroller?.removeEventListener("scroll", moved);
    };
  }, [isOpen, dim]);

  const open = () => {
    const el = box.current;
    const stage = el?.closest<HTMLElement>(".stage");
    if (!el || !stage) return;
    el.scrollIntoView({ block: "nearest" }); // a half-visible field: bring it in first, then place the list by it
    const s = stage.getBoundingClientRect();
    const r = el.getBoundingClientRect();
    const area = el.closest(".body")?.getBoundingClientRect() ?? s;
    const k = s.width / stage.offsetWidth; // the stage is CSS-scaled to the monitor: work in canvas px
    const below = (area.bottom - r.bottom) / k, above = (r.top - area.top) / k;
    const up = below < PANEL_MAX && above > below;
    setPlace({
      stage,
      style: {
        left: (r.left - s.left) / k,
        width: r.width / k,
        maxHeight: Math.min(PANEL_MAX, (up ? above : below) - GAP),
        ...(up ? { bottom: (s.bottom - r.top) / k + GAP } : { top: (r.bottom - s.top) / k + GAP }),
      },
    });
  };

  const panel = (id: string, children: ReactNode) =>
    place &&
    createPortal(
      <>
        {dim && <div className="select-backdrop" onPointerDown={close} aria-hidden />}
        <div className="select-panel" role="listbox" id={id} ref={list} style={place.style}>{children}</div>
      </>,
      place.stage,
    );
  return { box, isOpen, open, close, panel };
}

/** Kiosk dropdown: pick one of a fixed list. */
export function Select({ value, onChange, options, placeholder }: {
  value: string;
  onChange: (value: string) => void;
  options: { value: string; label: string }[];
  placeholder: string;
}) {
  const f = useFieldList(true);
  const id = useId();
  const current = options.find((o) => o.value === value);
  return (
    <div className="select" ref={f.box}>
      <button type="button" role="combobox" aria-haspopup="listbox" aria-expanded={f.isOpen} aria-controls={id}
        className={`input select-trigger${current ? "" : " empty"}`} onClick={() => (f.isOpen ? f.close() : f.open())}>
        {current?.label ?? placeholder}
      </button>
      {f.panel(id, options.map((o) => (
        <button type="button" role="option" key={o.value} aria-selected={o.value === value}
          className={`select-option${o.value === value ? " on" : ""}`} onClick={() => { onChange(o.value); f.close(); }}>
          <span>{o.label}</span>
          {o.value === value && <Check size={32} strokeWidth={2.5} aria-hidden />}
        </button>
      )))}
    </div>
  );
}

/** Free text with suggestions from a master list (device type, brand): anything may be typed; matches are offered. */
export function Suggest({ value, onChange, options, maxLength }: {
  value: string;
  onChange: (value: string) => void;
  options: string[];
  maxLength: number;
}) {
  const f = useFieldList(false);
  const id = useId();
  const q = value.trim().toLowerCase();
  const matches = options.filter((o) => o.toLowerCase().includes(q) && o.toLowerCase() !== q).slice(0, 6);
  const show = (next: string) => {
    const nq = next.trim().toLowerCase();
    const any = options.some((o) => o.toLowerCase().includes(nq) && o.toLowerCase() !== nq);
    if (any) f.open();
    else f.close();
  };
  return (
    <div className="select" ref={f.box}>
      <input className="input" value={value} maxLength={maxLength} autoComplete="off" role="combobox"
        aria-expanded={f.isOpen} aria-controls={id} aria-autocomplete="list"
        onFocus={() => show(value)} onChange={(e) => { onChange(e.target.value); show(e.target.value); }} />
      {matches.length > 0 && f.panel(id, matches.map((o) => (
        <button type="button" role="option" key={o} aria-selected={false} className="select-option"
          onClick={() => { onChange(o); f.close(); }}>
          <span>{o}</span>
        </button>
      )))}
    </div>
  );
}

const SEARCH_MIN = 3;
const SEARCH_WAIT = 300; // ms after the last key: one request per pause, not per letter

/** Search a large list as you type (the pendamping, from visitor data): waits for a pause, ignores answers that
 *  arrive after a newer search, and shows every state (too short, searching, nothing found, failed). */
export function PersonSearch({ value, onChange, search }: {
  value: PersonHit | null;
  onChange: (p: PersonHit | null) => void;
  search: (q: string) => Promise<PersonHit[]>;
}) {
  const t = useT();
  const f = useFieldList(false);
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const [q, setQ] = useState("");
  const [state, setState] = useState<{ kind: "idle" | "short" | "busy" | "error" } | { kind: "done"; hits: PersonHit[] }>({ kind: "idle" });
  const latest = useRef(0);

  useEffect(() => {
    const term = q.trim();
    if (!term) return setState({ kind: "idle" });
    if (term.length < SEARCH_MIN) return setState({ kind: "short" });
    const n = ++latest.current;
    setState({ kind: "busy" });
    const timer = setTimeout(() => {
      search(term)
        .then((hits) => n === latest.current && setState({ kind: "done", hits }))
        .catch(() => n === latest.current && setState({ kind: "error" }));
    }, SEARCH_WAIT);
    return () => clearTimeout(timer);
  }, [q]);

  if (value) {
    return (
      <div className="person-picked">
        <div>
          <b>{value.name}</b>
          <span>{value.id_type_name} {value.id_number_masked}{value.company ? ` · ${value.company}` : ""}</span>
        </div>
        <button type="button" className="btn ghost" onClick={() => { onChange(null); setQ(""); setTimeout(() => input.current?.focus()); }}>
          {t("person.change")}
        </button>
      </div>
    );
  }

  const note = (text: string) => <div className="select-note" role="status">{text}</div>;
  return (
    <div className="select" ref={f.box}>
      <div className="search-input">
        <Search size={30} aria-hidden />
        <input ref={input} className="input" value={q} maxLength={50} autoComplete="off" role="combobox"
          aria-expanded={f.isOpen} aria-controls={id} aria-autocomplete="list" placeholder={t("person.placeholder")}
          onFocus={() => q.trim() && f.open()} onChange={(e) => { setQ(e.target.value); if (e.target.value.trim()) f.open(); else f.close(); }} />
      </div>
      {f.panel(id,
        state.kind === "short" ? note(t("person.short"))
        : state.kind === "busy" ? note(t("person.searching"))
        : state.kind === "error" ? note(t("person.error"))
        : state.kind === "done" && state.hits.length === 0 ? note(t("person.none"))
        : state.kind === "done" ? state.hits.map((p) => (
          <button type="button" role="option" key={p.id} aria-selected={false} className="select-option person"
            onClick={() => { onChange(p); f.close(); }}>
            <span><b>{p.name}</b><small>{p.id_type_name} {p.id_number_masked}{p.company ? ` · ${p.company}` : ""}</small></span>
          </button>
        ))
        : null,
      )}
    </div>
  );
}

export function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button type="button" className={`chip${on ? " on" : ""}`} aria-pressed={on} onClick={onClick}>
      {children}
    </button>
  );
}

export function OptionCard({
  on,
  onClick,
  icon,
  title,
  hint,
  wide,
}: {
  on: boolean;
  onClick: () => void;
  icon: ReactNode;
  title: string;
  hint?: string;
  wide?: boolean;
}) {
  return (
    <button type="button" className={`opt${on ? " on" : ""}${wide ? " wide" : ""}`} aria-pressed={on} onClick={onClick}>
      <span className="ico">{icon}</span>
      <span className="opt-text">
        <b>{title}</b>
        {hint && <span>{hint}</span>}
      </span>
    </button>
  );
}

export function ErrorText({ code }: { code?: string }) {
  const t = useT();
  return code ? <p className="field-error" role="alert">{t(code)}</p> : null;
}
