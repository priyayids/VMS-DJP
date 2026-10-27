import { useState } from "react";
import { AlertTriangle, Keyboard, RotateCcw } from "lucide-react";
import { useT } from "../i18n";
import { useFlow } from "../flow";
import { NavFooter, Shell } from "../ui";
import { readCard } from "../prototype/mockApi";

type State = "waiting" | "reading" | "failed";

const firstName = (full: string) => {
  const w = full.trim().split(/\s+/)[0] ?? "";
  return w.charAt(0) + w.slice(1).toLowerCase();
};

export function Scan() {
  const t = useT();
  const { draft, update, go, setOcrFilled, setReturningName } = useFlow();
  const [state, setState] = useState<State>("waiting");

  const simulate = async (ok: boolean) => {
    setState("reading");
    try {
      const r = await readCard(draft.idType!, ok);
      update({ name: r.name, idNumber: r.idNumber, ...(r.returning ?? {}) });
      setOcrFilled(true);
      setReturningName(r.returning ? firstName(r.name) : null);
      go("personal");
    } catch {
      setState("failed");
    }
  };

  const manual = () => {
    setOcrFilled(false);
    setReturningName(null);
    go("personal");
  };

  return (
    <Shell
      screen="scan"
      title={state === "failed" ? t("scan.failed") : t("scan.title")}
      sub={state === "failed" ? t("scan.failedSub") : t("scan.sub")}
      footer={<NavFooter hideNext busy={state === "reading"} />}
    >
      {state !== "failed" ? (
        <div className="scan-stage">
          <div className={`scanner ${state}`} aria-hidden="true">
            <div className="scanner-bed" />
            <div className="id-card">
              <span className="id-photo" />
              <span className="id-line l1" />
              <span className="id-line l2" />
              <span className="id-line l3" />
            </div>
            <div className="scan-beam" />
          </div>
          <p className="scan-status" aria-live="polite">
            {state === "reading" ? t("scan.reading") : t("scan.waiting")}
          </p>
          {state === "reading" ? (
            <div className="progress-indeterminate" />
          ) : (
            <div className="proto-actions">
              <button className="btn proto" onClick={() => simulate(true)}>{t("scan.protoOk")}</button>
              <button className="btn proto" onClick={() => simulate(false)}>{t("scan.protoFail")}</button>
            </div>
          )}
          {state === "waiting" && (
            <button className="link" onClick={manual}>
              <Keyboard size={28} /> {t("scan.manual")}
            </button>
          )}
        </div>
      ) : (
        <div className="fail-card">
          <AlertTriangle size={72} strokeWidth={1.6} />
          <button className="btn primary" onClick={() => setState("waiting")}>
            <RotateCcw size={32} /> {t("scan.retry")}
          </button>
          <button className="btn ghost wide" onClick={manual}>
            <Keyboard size={32} /> {t("scan.manual")}
          </button>
        </div>
      )}
    </Shell>
  );
}
