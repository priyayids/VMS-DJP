import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { CheckCircle2, ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight, Eye, EyeOff, Inbox, Search, X, XCircle } from "lucide-react";
import type { Tone } from "./labels";

// ---------- formatting ----------
const ID = "id-ID";
export const fmtDate = (s: string) => new Date(s.length === 10 ? s + "T00:00" : s).toLocaleDateString(ID, { day: "numeric", month: "short", year: "numeric" });
export const fmtTime = (s: string) => new Date(s).toLocaleTimeString(ID, { hour: "2-digit", minute: "2-digit", hour12: false }).replace(".", ":");
export const fmtDateTime = (s: string) => `${fmtDate(s)}, ${fmtTime(s)}`;
export const fmtRange = (a: string, b: string) => (a === b ? fmtDate(a) : `${fmtDate(a)} – ${fmtDate(b)}`);
export function fmtAgo(s: string) {
  const m = Math.round((Date.now() - new Date(s).getTime()) / 60000);
  if (m < 1) return "baru saja";
  if (m < 60) return `${m} mnt lalu`;
  if (m < 1440) return `${Math.round(m / 60)} jam lalu`;
  return `${Math.round(m / 1440)} hari lalu`;
}
export function fmtDuration(a: string, b: string | null) {
  const m = Math.round(((b ? new Date(b) : new Date()).getTime() - new Date(a).getTime()) / 60000);
  return m < 60 ? `${m} mnt` : `${Math.floor(m / 60)} j ${m % 60} mnt`;
}

// ---------- primitives ----------
/** The one badge: soft tint, darker text of the same hue. For states that need attention, not decoration. */
export const Badge = ({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) => (
  <span className={`a-badge ${tone}`}>{children}</span>
);

export function Avatar({ name, photo, size = 40 }: { name: string; photo?: string | null; size?: number }) {
  const initials = name.split(/\s+/).map((w) => w[0]).join("").slice(0, 2);
  return (
    <span className="a-avatar" style={{ width: size, height: size, fontSize: size * 0.38 }}>
      {photo ? <img src={photo} alt="" /> : initials}
    </span>
  );
}

/** A visitor's face photo that opens full size on click, so staff can check the face against the person at the desk. */
export function FacePhoto({ name, photo, size }: { name: string; photo: string | null; size: number }) {
  const [zoom, setZoom] = useState(false);
  if (!photo) return <Avatar name={name} size={size} />;
  return (
    <>
      <button type="button" className="a-face" onClick={() => setZoom(true)} aria-label={`Perbesar foto ${name}`}>
        <Avatar name={name} photo={photo} size={size} />
      </button>
      {zoom && createPortal(<PhotoZoom caption={name} alt={`Foto wajah ${name}`} src={photo} onClose={() => setZoom(false)} />, document.body)}
    </>
  );
}

/** An image that opens full size when clicked (same viewer as FacePhoto). */
export function ZoomableImage({ src, alt, caption }: { src: string; alt: string; caption: string }) {
  const [zoom, setZoom] = useState(false);
  return (
    <>
      <button type="button" className="a-zoomable" onClick={() => setZoom(true)} aria-label={`Perbesar: ${alt}`}>
        <img src={src} alt={alt} />
      </button>
      {zoom && createPortal(<PhotoZoom caption={caption} alt={alt} src={src} onClose={() => setZoom(false)} />, document.body)}
    </>
  );
}

function PhotoZoom({ caption, alt, src, onClose }: { caption: string; alt: string; src: string; onClose: () => void }) {
  useEffect(() => {
    // capture + stop: Esc closes only the photo, not the drawer underneath
    const on = (e: KeyboardEvent) => { if (e.key === "Escape") { e.stopPropagation(); onClose(); } };
    window.addEventListener("keydown", on, true);
    return () => window.removeEventListener("keydown", on, true);
  }, [onClose]);
  return (
    <div className="a-overlay center a-zoom" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <figure role="dialog" aria-modal="true" aria-label={alt}>
        <img src={src} alt={alt} />
        <figcaption>
          <b>{caption}</b>
          <button className="a-icon-btn a-close" onClick={onClose} aria-label="Tutup" autoFocus><X size={20} /></button>
        </figcaption>
      </figure>
    </div>
  );
}

type BtnKind = "primary" | "navy" | "ghost" | "danger" | "subtle";
export function Button({
  kind = "ghost", icon, children, small, ...rest
}: { kind?: BtnKind; icon?: ReactNode; small?: boolean } & React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button type="button" className={`a-btn ${kind}${small ? " small" : ""}${children ? "" : " icon-only"}`} {...rest}>
      {icon}
      {children}
    </button>
  );
}

export function PageHeader({ title, sub, actions }: { title: string; sub?: string; actions?: ReactNode }) {
  return (
    <div className="a-page-head">
      <div>
        <h1>{title}</h1>
        {sub && <p>{sub}</p>}
      </div>
      {actions && <div className="a-row">{actions}</div>}
    </div>
  );
}

export const Card = ({ title, actions, children, pad = true, className = "" }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; pad?: boolean; className?: string }) => (
  <section className={`a-card ${className}`}>
    {(title || actions) && (
      <header className="a-card-head">
        <h2>{title}</h2>
        {actions}
      </header>
    )}
    <div className={pad ? "a-card-body" : ""}>{children}</div>
  </section>
);

export function SearchInput({ value, onChange, placeholder = "Cari…" }: { value: string; onChange: (v: string) => void; placeholder?: string }) {
  return (
    <label className="a-search">
      <Search size={18} />
      <input value={value} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />
      {value && (
        <button type="button" aria-label="Hapus pencarian" onClick={() => onChange("")}>
          <X size={16} />
        </button>
      )}
    </label>
  );
}

export function Tabs<T extends string>({ items, value, onChange }: { items: { id: T; label: string; count?: number }[]; value: T; onChange: (v: T) => void }) {
  return (
    <div className="a-tabs" role="tablist">
      {items.map((i) => (
        <button key={i.id} role="tab" aria-selected={i.id === value} className={i.id === value ? "on" : ""} onClick={() => onChange(i.id)}>
          {i.label}
          {i.count !== undefined && <span className="count">{i.count.toLocaleString("id-ID")}</span>}
        </button>
      ))}
    </div>
  );
}

export function Field({ label, error, hint, children }: { label: string; error?: string; hint?: string; children: ReactNode }) {
  return (
    <label className={`a-field${error ? " invalid" : ""}`}>
      <span className="a-label">{label}</span>
      {children}
      {error ? <span className="a-error">{error}</span> : hint ? <span className="a-hint">{hint}</span> : null}
    </label>
  );
}

/** Password box with a show/hide button. */
export function PasswordInput(props: Omit<React.InputHTMLAttributes<HTMLInputElement>, "type" | "className">) {
  const [show, setShow] = useState(false);
  return (
    <div className="a-input-wrap">
      <input {...props} className="a-input" type={show ? "text" : "password"} />
      <button type="button" className="a-icon-btn" aria-label={show ? "Sembunyikan kata sandi" : "Tampilkan kata sandi"} aria-pressed={show}
        onClick={() => setShow(!show)}>
        {show ? <EyeOff size={18} /> : <Eye size={18} />}
      </button>
    </div>
  );
}

// ---------- table with client-side pagination ----------
export interface Column<T> { key: string; header: string; render: (row: T) => ReactNode; width?: string | number; align?: "right" | "center" }

const SIZE_KEY = "djp-vms-page-size:";

/** Page and rows-per-page of one table. The size is remembered per table (`id`) in this browser;
 *  the page goes back to 1 whenever `filters` change, so a new search never opens on an empty page 40. */
export function usePaging(id: string, defaultSize: number, filters: unknown[] = []) {
  const [size, setSizeState] = useState(() => (id && Number(localStorage.getItem(SIZE_KEY + id))) || defaultSize);
  const [page, setPage] = useState(1);
  const key = JSON.stringify(filters);
  const [seen, setSeen] = useState(key);
  if (seen !== key) { setSeen(key); setPage(1); } // during render: no fetch of the old page with the new filters
  const setSize = (n: number) => {
    if (id) localStorage.setItem(SIZE_KEY + id, String(n));
    setSizeState(n);
    setPage(1);
  };
  return { page, size, defaultSize, setPage, setSize, limit: size, offset: (page - 1) * size };
}
export type Paging = ReturnType<typeof usePaging>;

/** Page numbers to show; 0 is a gap. Always the first and last page, the current one and its neighbours. */
export function pageList(page: number, pages: number): number[] {
  const lo = Math.max(1, Math.min(page - 1, pages - 4));
  const hi = Math.min(pages, Math.max(page + 1, 5));
  const out: number[] = [];
  if (lo > 1) out.push(1);
  if (lo > 2) out.push(lo === 3 ? 2 : 0); // a gap never hides just one page
  for (let x = lo; x <= hi; x++) out.push(x);
  if (hi < pages - 1) out.push(hi === pages - 2 ? pages - 1 : 0);
  if (hi < pages) out.push(pages);
  return out;
}

const num = (n: number) => n.toLocaleString("id-ID");

function Pager({ total, p }: { total: number; p: Paging }) {
  const pages = Math.max(1, Math.ceil(total / p.size));
  const sizes = [...new Set([p.defaultSize, 10, 25, 50])].sort((a, b) => a - b);
  useEffect(() => { if (p.page > pages) p.setPage(pages); }, [p.page, pages]); // the last page emptied (approved, deleted)
  if (total <= sizes[0]) return null;
  return (
    <div className="a-pager">
      <span>{num(p.offset + 1)}–{num(Math.min(p.offset + p.size, total))} dari {num(total)}</span>
      <div className="a-row">
        <label className="a-row tight">
          Baris per halaman
          <select className="a-input sm" value={p.size} onChange={(e) => p.setSize(Number(e.target.value))}>
            {sizes.map((n) => <option key={n} value={n}>{n}</option>)}
          </select>
        </label>
        <nav className="a-pages" aria-label="Halaman">
          <Button small icon={<ChevronsLeft size={16} />} disabled={p.page === 1} onClick={() => p.setPage(1)} aria-label="Halaman pertama" />
          <Button small icon={<ChevronLeft size={16} />} disabled={p.page === 1} onClick={() => p.setPage(p.page - 1)} aria-label="Sebelumnya" />
          {pageList(p.page, pages).map((x, i) => x === 0 ? <span key={`gap${i}`} className="a-page-gap" aria-hidden>…</span> : (
            <button key={x} type="button" className={`a-page${x === p.page ? " on" : ""}`} aria-current={x === p.page ? "page" : undefined}
              aria-label={`Halaman ${x}`} onClick={() => p.setPage(x)}>{num(x)}</button>
          ))}
          <Button small icon={<ChevronRight size={16} />} disabled={p.page === pages} onClick={() => p.setPage(p.page + 1)} aria-label="Berikutnya" />
          <Button small icon={<ChevronsRight size={16} />} disabled={p.page === pages} onClick={() => p.setPage(pages)} aria-label="Halaman terakhir" />
        </nav>
      </div>
    </div>
  );
}

/** Server paging: pass `paging` and `total`, `rows` is the current page. Without `total` the rows are all
 *  in memory and paged here (`id` remembers the page size). */
export function Table<T extends { id: string | number }>({
  columns, rows, onRowClick, empty = "Tidak ada data", pageSize = 10, selectedId, id = "", paging, total,
}: {
  columns: Column<T>[]; rows: T[]; onRowClick?: (r: T) => void; empty?: string; pageSize?: number; selectedId?: string | number | null;
  id?: string; paging?: Paging; total?: number;
}) {
  const own = usePaging(id, pageSize);
  const p = paging ?? own;
  const server = total !== undefined;
  const slice = server ? rows : rows.slice(p.offset, p.offset + p.size);

  return (
    <div className="a-table-wrap">
      <table className="a-table">
        <thead>
          <tr>
            <th className="a-no">No.</th>
            {columns.map((c) => <th key={c.key} style={{ width: c.width, textAlign: c.align }}>{c.header}</th>)}
          </tr>
        </thead>
        <tbody>
          {slice.map((r, i) => (
            <tr
              key={r.id}
              className={`${onRowClick ? "clickable" : ""}${selectedId === r.id ? " selected" : ""}`}
              onClick={onRowClick ? () => onRowClick(r) : undefined}
              tabIndex={onRowClick ? 0 : undefined}
              onKeyDown={onRowClick ? (e) => e.key === "Enter" && onRowClick(r) : undefined}
            >
              <td className="a-no">{num(p.offset + i + 1)}</td>
              {columns.map((c) => <td key={c.key} style={{ textAlign: c.align }}>{c.render(r)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
      {slice.length === 0 && (
        <div className="a-empty">
          <Inbox size={36} strokeWidth={1.5} />
          <p>{empty}</p>
        </div>
      )}
      <Pager total={server ? total : rows.length} p={p} />
    </div>
  );
}

// ---------- drawer & modal ----------
// Open drawers/modals, newest last: Esc closes only the top one (a reject dialog, not the visit under it).
const escStack: symbol[] = [];
function useEscape(open: boolean, onClose: () => void) {
  const close = useRef(onClose);
  close.current = onClose; // a new callback each render must not move this dialog in the stack
  useEffect(() => {
    if (!open) return;
    const me = Symbol();
    escStack.push(me);
    const on = (e: KeyboardEvent) => e.key === "Escape" && escStack.at(-1) === me && close.current();
    window.addEventListener("keydown", on);
    return () => {
      window.removeEventListener("keydown", on);
      escStack.splice(escStack.indexOf(me), 1);
    };
  }, [open]);
}

export function Drawer({ open, onClose, title, sub, children, footer, wide }: { open: boolean; onClose: () => void; title: ReactNode; sub?: ReactNode; children: ReactNode; footer?: ReactNode; wide?: boolean }) {
  useEscape(open, onClose);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => { if (open) ref.current?.focus(); }, [open]);
  if (!open) return null;
  return (
    <div className="a-overlay" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <aside className={`a-drawer${wide ? " wide" : ""}`} role="dialog" aria-modal="true" tabIndex={-1} ref={ref}>
        <header>
          <div>
            <h2>{title}</h2>
            {sub && <div className="a-drawer-sub">{sub}</div>}
          </div>
          <button className="a-icon-btn a-close" onClick={onClose} aria-label="Tutup"><X size={22} /></button>
        </header>
        <div className="a-drawer-body">{children}</div>
        {footer && <footer>{footer}</footer>}
      </aside>
    </div>
  );
}

export function Modal({ open, onClose, title, sub, wide, medium, children, footer }: {
  open: boolean; onClose: () => void; title: string; sub?: ReactNode; wide?: boolean; medium?: boolean; children: ReactNode; footer: ReactNode;
}) {
  wide ||= medium; // medium = a wide modal (close button, scrolling, sticky footer) at form width
  useEscape(open, onClose);
  if (!open) return null;
  return (
    <div className="a-overlay center" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`a-modal${wide ? " wide" : ""}${medium ? " md" : ""}`} role="dialog" aria-modal="true" aria-label={title}>
        <header className="a-modal-head">
          <div>
            <h2>{title}</h2>
            {sub && <div className="a-modal-sub">{sub}</div>}
          </div>
          {wide && <button type="button" className="a-icon-btn a-close" aria-label="Tutup" onClick={onClose}><X size={18} /></button>}
        </header>
        {children}
        <footer>{footer}</footer>
      </div>
    </div>
  );
}

/** Outcome of an action the user must notice (an export that did or didn't download): one icon, one message, OK. */
export function AlertDialog({ kind, title, children, onClose }: { kind: "success" | "danger"; title: string; children: ReactNode; onClose: () => void }) {
  useEscape(true, onClose);
  return (
    <div className="a-overlay center" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`a-modal a-alert ${kind}`} role="alertdialog" aria-modal="true" aria-labelledby="a-alert-title">
        <span className="a-alert-ico" aria-hidden="true">{kind === "success" ? <CheckCircle2 size={32} /> : <XCircle size={32} />}</span>
        <h2 id="a-alert-title">{title}</h2>
        <div className="a-alert-text">{children}</div>
        <Button kind="navy" autoFocus onClick={onClose}>OK</Button>
      </div>
    </div>
  );
}

// ---------- toasts ----------
interface Toast { id: number; kind: "ok" | "err"; text: string }
const ToastCtx = createContext<(text: string, kind?: Toast["kind"]) => void>(() => {});
export const useToast = () => useContext(ToastCtx);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([]);
  const push = useCallback((text: string, kind: Toast["kind"] = "ok") => {
    const id = Date.now() + Math.random();
    setItems((x) => [...x, { id, kind, text }]);
    setTimeout(() => setItems((x) => x.filter((t) => t.id !== id)), 3500);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="a-toasts" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className={`a-toast ${t.kind}`}>
            {t.kind === "ok" ? <CheckCircle2 size={20} /> : <XCircle size={20} />}
            {t.text}
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}

export function KV({ k, children }: { k: string; children: ReactNode }) {
  return (
    <div className="a-kv">
      <span>{k}</span>
      <div>{children || <span className="c-empty" aria-label="Tidak ada">—</span>}</div>
    </div>
  );
}
