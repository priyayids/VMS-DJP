import { useContext, type ReactNode } from "react";
import { ChevronLeft, ChevronRight, Loader2 } from "lucide-react";
import { LangContext, useT, type Lang } from "./i18n";
import { PROGRESS, useFlow } from "./flow";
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
  nextLabel,
  busy,
  hideNext,
}: {
  onNext?: () => void;
  nextLabel?: string;
  busy?: boolean;
  hideNext?: boolean;
}) {
  const t = useT();
  const { back, fromReview } = useFlow();
  return (
    <>
      <button className="btn ghost" onClick={back} disabled={busy}>
        <ChevronLeft size={36} /> {t("nav.back")}
      </button>
      {!hideNext && (
        <button className="btn primary" onClick={onNext} disabled={busy} aria-busy={busy}>
          {busy ? <Loader2 className="spin" size={36} /> : null}
          {nextLabel ?? (fromReview ? t("nav.toReview") : t("nav.next"))}
          {!busy && <ChevronRight size={36} />}
        </button>
      )}
    </>
  );
}

export function Field({
  label,
  badge,
  error,
  required,
  children,
}: {
  label: string;
  badge?: string;
  required?: boolean;
  error?: string;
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
      </span>
      {children}
      {error && <span className="field-error" role="alert">{t(error)}</span>}
    </label>
  );
}

export const Req = () => <span className="req">*</span>;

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
  tag,
  wide,
}: {
  on: boolean;
  onClick: () => void;
  icon: ReactNode;
  title: string;
  hint?: string;
  tag?: ReactNode;
  wide?: boolean;
}) {
  return (
    <button type="button" className={`opt${on ? " on" : ""}${wide ? " wide" : ""}`} aria-pressed={on} onClick={onClick}>
      <span className="ico">{icon}</span>
      <span className="opt-text">
        <b>{title}</b>
        {hint && <span>{hint}</span>}
        {tag}
      </span>
    </button>
  );
}

export function ErrorText({ code }: { code?: string }) {
  const t = useT();
  return code ? <p className="field-error" role="alert">{t(code)}</p> : null;
}
