import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, Camera, Keyboard, PlugZap, Power, RotateCcw, ScanLine } from "lucide-react";
import { useT } from "../i18n";
import { useFlow } from "../flow";
import { NavFooter, Shell } from "../ui";
import { agentStatus, cancelScan, scanCard, ScanError, type AgentState } from "../api/agent";
import { readCard } from "../api/kiosk";
import type { OcrResult } from "../api/types";
import type { EntryMode } from "../types";
import { CardCamera } from "./CardCamera";
import { ScannerArt } from "./ScannerArt";

// scanner: waiting on the agent · reading: OCR on the server · failed: unreadable · camera/manual: photo instead
type Phase = "scanner" | "reading" | "failed" | "camera" | "manual";

const firstName = (full: string) => {
  const w = full.trim().split(/\s+/)[0] ?? "";
  return w.charAt(0) + w.slice(1).toLowerCase();
};

export function Scan() {
  const t = useT();
  const { draft, update, go, setOcrFilled, setReturningName } = useFlow();
  const cameraOnly = draft.idType === "PASPOR" || draft.idType === "LAINNYA"; // the scanner only takes ID-1 cards
  const [phase, setPhase] = useState<Phase>(cameraOnly ? "camera" : "scanner");
  const [agent, setAgent] = useState<AgentState>("connected");
  const [failures, setFailures] = useState(0);
  const [busy, setBusy] = useState(false);
  const [retry, setRetry] = useState(0); // bumped to try again after "scanner busy" (the agent state stays "connected")
  const scanning = useRef<AbortController | null>(null);
  const alive = useRef(true);

  const apply = useCallback(
    (r: OcrResult, mode: EntryMode) => {
      const ret = r.returning;
      update({
        name: r.fields.name ?? "",
        idNumber: r.fields.id_number ?? "",
        documentToken: r.document_token,
        entryMode: mode,
        ocrConfidence: r.confidence,
        ocrWarnings: r.warnings,
        returning: ret,
        photo: ret?.face_photo ?? null, // a new card never keeps the previous person's photo
        // Returning visitor (matched by NIK): the stored details and last face photo fill the form in full.
        ...(ret ? { name: ret.name, phone: ret.phone ?? "", email: ret.email ?? "", company: ret.company ?? "" } : {}),
      });
      setOcrFilled(Boolean(r.fields.name || r.fields.id_number));
      setReturningName(ret ? firstName(ret.name) : null);
      go("personal");
    },
    [go, setOcrFilled, setReturningName, update],
  );

  const read = useCallback(
    async (images: string[], source: "SCANNER" | "CAMERA") => {
      setPhase("reading");
      try {
        const r = await readCard({ id_type: draft.idType!, source, images });
        if (!alive.current) return;
        if (r.warnings.includes("no_data_side")) {
          setFailures((f) => f + 1);
          setPhase("failed");
        } else apply(r, source === "SCANNER" ? "SCAN" : "CAMERA");
      } catch {
        if (alive.current) setPhase("failed");
      }
    },
    [apply, draft.idType],
  );

  // Agent status every 2 s while waiting for a card; the badge tells the visitor what to do.
  useEffect(() => {
    if (phase !== "scanner") return;
    let stop = false;
    const poll = async () => {
      const s = await agentStatus();
      if (!stop) setAgent(s);
    };
    poll();
    const id = setInterval(poll, 2000);
    return () => {
      stop = true;
      clearInterval(id);
    };
  }, [phase]);

  // Start waiting for a card as soon as the scanner is on; "no card yet" simply waits again.
  // Deferred a tick: a StrictMode remount cancels the timer instead of leaving an orphan scan holding the scanner.
  useEffect(() => {
    if (phase !== "scanner" || agent !== "connected" || scanning.current) return;
    const timer = setTimeout(() => startScan(), 300);
    return () => clearTimeout(timer);
  }, [agent, phase, read, retry]);

  const startScan = () => {
    if (scanning.current) return;
    const ctl = new AbortController();
    scanning.current = ctl;
    // Only clear our own scan: a scan aborted by a remount must not drop the one that replaced it.
    const done = () => {
      if (scanning.current === ctl) scanning.current = null;
    };
    scanCard(60, ctl.signal)
      .then((faces) => {
        done();
        if (alive.current) read(faces, "SCANNER");
      })
      .catch((e: unknown) => {
        done();
        if (!alive.current || !(e instanceof ScanError)) return;
        if (e.reason === "no_card") setRetry((n) => n + 1);
        else if (e.reason === "scanner_off") setAgent("disconnected");
        else if (e.reason === "unreachable") setAgent("unreachable");
        else if (e.reason === "scan_failed") {
          setFailures((f) => f + 1);
          setPhase("failed");
        } else if (e.reason === "busy") setTimeout(() => alive.current && setRetry((n) => n + 1), 2000);
      });
  };

  // Leaving the screen (incl. the idle reset) must free the scanner, or it keeps holding the card.
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      if (scanning.current) {
        scanning.current.abort();
        scanning.current = null; // StrictMode remounts: the scan effect must be free to start again
        cancelScan();
      }
    };
  }, []);

  const toCamera = (p: "camera" | "manual") => {
    if (scanning.current) {
      scanning.current.abort();
      scanning.current = null;
      cancelScan();
    }
    setPhase(p);
  };

  const manualPhoto = async (b64: string) => {
    setBusy(true);
    try {
      const r = await readCard({ id_type: draft.idType!, source: "CAMERA", images: [b64], ocr: false });
      if (!alive.current) return; // reset meanwhile: this token must not leak into the next visitor's session
      update({ documentToken: r.document_token, entryMode: "MANUAL", ocrConfidence: {}, ocrWarnings: [], returning: null });
      setOcrFilled(false);
      setReturningName(null);
      go("personal");
    } catch {
      if (alive.current) setPhase("failed");
    } finally {
      if (alive.current) setBusy(false);
    }
  };

  const title =
    phase === "failed" ? t("scan.unreadable")
    : phase === "camera" ? t("scan.cameraTitle")
    : phase === "manual" ? t("scan.manualTitle")
    : agent === "unreachable" ? t("scan.agentDown")
    : t("scan.title");
  const sub =
    phase === "failed" ? t("scan.unreadableSub")
    : phase === "camera" ? t("scan.cameraSub")
    : phase === "manual" ? t("scan.manualSub")
    : agent === "unreachable" ? t("scan.agentDownSub")
    : t("scan.sub");

  return (
    <Shell screen="scan" title={title} sub={sub} footer={<NavFooter hideNext busy={phase === "reading" || busy} />}>
      {phase === "camera" || phase === "manual" ? (
        <>
          <CardCamera busy={busy} onCapture={phase === "manual" ? manualPhoto : (b) => read([b], "CAMERA")} />
          {phase === "camera" && (
            <button className="link" onClick={() => setPhase("manual")}>
              <Keyboard size={28} /> {t("scan.manual")}
            </button>
          )}
        </>
      ) : phase === "failed" ? (
        <div className="fail-card">
          <AlertTriangle size={72} strokeWidth={1.6} />
          {!cameraOnly && (
            <button className={`btn ${failures >= 2 ? "ghost wide" : "primary"}`} onClick={() => setPhase("scanner")}>
              <RotateCcw size={32} /> {t("scan.retry")}
            </button>
          )}
          <button className={`btn ${failures >= 2 || cameraOnly ? "primary" : "ghost wide"}`} onClick={() => toCamera("camera")}>
            <Camera size={32} /> {t("scan.useCamera")}
          </button>
          <button className="link" onClick={() => toCamera("manual")}>
            <Keyboard size={28} /> {t("scan.manual")}
          </button>
        </div>
      ) : (
        <div className="scan-stage">
          <div className="scanner-box">
            <ScannerArt reading={phase === "reading"} />
          </div>
          {phase === "reading" ? (
            <>
              <p className="scan-status" aria-live="polite">{t("scan.reading")}</p>
              <div className="progress-indeterminate" />
            </>
          ) : (
            <p className={`scan-badge ${agent}`} aria-live="polite">
              {agent === "connected" || agent === "busy" ? (
                <><ScanLine size={30} /> {t("scan.ready")} · {t("scan.waiting")}</>
              ) : agent === "disconnected" ? (
                <><Power size={30} /> {t("scan.off")} — {t("scan.offSub")}</>
              ) : (
                <><PlugZap size={30} /> {t("scan.agentDown")}</>
              )}
            </p>
          )}
          {phase === "scanner" && (
            <>
              <ol className="scan-steps">
                <li>{t("scan.step1")}</li>
                <li>{t("scan.step2")}</li>
                <li>{t("scan.step3")}</li>
              </ol>
              <button className={`btn ${agent === "unreachable" ? "primary" : "ghost wide"}`} onClick={() => toCamera("camera")}>
                <Camera size={32} /> {t("scan.useCamera")}
              </button>
              <button className="link" onClick={() => toCamera("manual")}>
                <Keyboard size={28} /> {t("scan.manual")}
              </button>
            </>
          )}
        </div>
      )}
    </Shell>
  );
}
