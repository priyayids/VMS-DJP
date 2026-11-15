import { Component, useEffect, useState, type ErrorInfo, type ReactNode } from "react";
import { RotateCcw, TriangleAlert } from "lucide-react";
import { useT } from "./i18n";

const RESTART_S = 15;
// A full reload: a clean state for the next visitor; the kiosk token is kept in localStorage.
const restart = () => window.location.reload();

/** Instead of a white screen when a kiosk screen crashes: say so, and restart on a tap or by itself. */
export class KioskCrashGuard extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("kiosk screen crashed", error, info.componentStack); // ends up in the browser log for support
  }

  render() {
    return this.state.failed ? <CrashScreen /> : this.props.children;
  }
}

function CrashScreen() {
  const t = useT();
  const [left, setLeft] = useState(RESTART_S);
  useEffect(() => {
    if (left <= 0) return restart();
    const id = setTimeout(() => setLeft(left - 1), 1000);
    return () => clearTimeout(id);
  }, [left]);

  return (
    <div className="kiosk-blocked">
      <img src="/logo-djp.png" alt="Kementerian Keuangan · Direktorat Jenderal Pajak" className="logo-lg" />
      <div className="kiosk-blocked-body" role="alert">
        <span className="kiosk-blocked-ico" aria-hidden="true"><TriangleAlert size={88} strokeWidth={1.75} /></span>
        <h1>{t("crash.title")}</h1>
        <p>{t("crash.sub", { s: left })}</p>
      </div>
      <button className="btn primary crash-restart" onClick={restart}>
        <RotateCcw size={32} /> {t("crash.restart")}
      </button>
    </div>
  );
}
