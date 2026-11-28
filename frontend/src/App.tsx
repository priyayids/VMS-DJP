import { useCallback, useEffect, useLayoutEffect, useMemo, useState } from "react";
import { flushSync } from "react-dom";
import { MonitorX, ServerOff } from "lucide-react";
import { LangContext, translate, type Lang } from "./i18n";
import { FlowContext, ORDER, type Flow } from "./flow";
import { KioskCrashGuard } from "./KioskCrash";
import { emptyDraft, type Draft, type Screen } from "./types";
import { Saver } from "./screens/Saver";
import { IdType } from "./screens/IdType";
import { Scan } from "./screens/Scan";
import { Badge } from "./screens/Badge";
import { Personal } from "./screens/Personal";
import { Photo } from "./screens/Photo";
import { Visit } from "./screens/Visit";
import { Devices } from "./screens/Devices";
import { Review } from "./screens/Review";
import { Ticket } from "./screens/Ticket";
import { kioskEnrolled, kioskOptions } from "./api/kiosk";
import type { KioskOptions } from "./api/types";
import { OptionsContext } from "./kioskData";

const W = 1080;
const H = 1920;
const IDLE_MS = 90_000;
const IDLE_GRACE_S = 15;

const SCREENS: Record<Screen, () => React.JSX.Element> = {
  saver: Saver,
  idType: IdType,
  scan: Scan,
  badge: Badge,
  personal: Personal,
  photo: Photo,
  visit: Visit,
  devices: Devices,
  review: Review,
  ticket: Ticket,
};

// Scale the fixed 1080×1920 kiosk canvas to fit any monitor; on the real kiosk scale is 1.
function useStageScale() {
  const calc = () => Math.min(window.innerWidth / W, window.innerHeight / H);
  const [scale, setScale] = useState(calc);
  useLayoutEffect(() => {
    const on = () => setScale(calc());
    window.addEventListener("resize", on);
    return () => window.removeEventListener("resize", on);
  }, []);
  return scale;
}

function transition(fn: () => void) {
  if (!document.startViewTransition || matchMedia("(prefers-reduced-motion: reduce)").matches) return fn();
  document.startViewTransition(() => flushSync(fn));
}

export default function App() {
  const scale = useStageScale();
  const [lang, setLang] = useState<Lang>("id");
  const [screen, setScreen] = useState<Screen>("saver");
  const [draft, setDraft] = useState<Draft>(emptyDraft);
  const [fromReview, setFromReview] = useState(false);
  const [ocrFilled, setOcrFilled] = useState(false);
  const [returningName, setReturningName] = useState<string | null>(null);
  const [ticket, setTicket] = useState<string | null>(null);
  const [idleLeft, setIdleLeft] = useState<number | null>(null);
  const [options, setOptions] = useState<KioskOptions | null>(null);
  const [offline, setOffline] = useState(false);
  const atSaver = screen === "saver";

  // Masters are (re)loaded whenever the kiosk is back on the screensaver, so admin changes show up for the next visitor.
  useEffect(() => {
    if (!atSaver || !kioskEnrolled()) return;
    let alive = true;
    let retry: ReturnType<typeof setTimeout>;
    const load = () =>
      kioskOptions()
        .then((o) => alive && (setOptions(o), setOffline(false)))
        .catch(() => {
          if (!alive) return;
          setOffline(true);
          retry = setTimeout(load, 5000);
        });
    load();
    return () => {
      alive = false;
      clearTimeout(retry);
    };
  }, [atSaver]);

  const update = useCallback((patch: Partial<Draft>) => setDraft((d) => ({ ...d, ...patch })), []);

  const go = useCallback(
    (s: Screen) =>
      transition(() => {
        setFromReview((prev) => (s === "review" ? false : screen === "review" ? true : prev));
        setScreen(s);
      }),
    [screen],
  );

  // Wipes every trace of the visitor (draft incl. photo data URL, OCR flags, ticket) — next visitor starts clean.
  const reset = useCallback(
    () =>
      transition(() => {
        setDraft(emptyDraft());
        setFromReview(false);
        setOcrFilled(false);
        setReturningName(null);
        setTicket(null);
        setIdleLeft(null);
        setLang("id");
        setScreen("saver");
      }),
    [],
  );

  const next = useCallback(() => {
    if (fromReview) return go("review");
    go(ORDER[ORDER.indexOf(screen) + 1] ?? "review");
  }, [fromReview, go, screen]);

  const back = useCallback(() => {
    if (fromReview) return go("review");
    // Kartu Visitor sits beside the ORDER: badge ↔ idType, and its form steps back to the badge, not the scanner.
    if (screen === "badge") return go("idType");
    if (screen === "personal" && draft.entryMode === "BUILDING") return go("badge");
    const i = ORDER.indexOf(screen);
    i <= 0 ? reset() : go(ORDER[i - 1]);
  }, [draft.entryMode, fromReview, go, reset, screen]);

  // Idle detection: any touch/key restarts the timer; the saver and ticket screens manage themselves.
  useEffect(() => {
    if (screen === "saver" || screen === "ticket") return;
    let timer = setTimeout(() => setIdleLeft(IDLE_GRACE_S), IDLE_MS);
    const activity = () => {
      clearTimeout(timer);
      timer = setTimeout(() => setIdleLeft(IDLE_GRACE_S), IDLE_MS);
    };
    const events = ["pointerdown", "keydown", "input"] as const;
    events.forEach((e) => window.addEventListener(e, activity, true));
    return () => {
      clearTimeout(timer);
      events.forEach((e) => window.removeEventListener(e, activity, true));
    };
  }, [screen]);

  useEffect(() => {
    if (idleLeft === null) return;
    if (idleLeft <= 0) return reset();
    const id = setTimeout(() => setIdleLeft(idleLeft - 1), 1000);
    return () => clearTimeout(id);
  }, [idleLeft, reset]);

  const flow: Flow = useMemo(
    () => ({
      draft, update, go, next, back, reset, fromReview,
      ocrFilled, setOcrFilled, returningName, setReturningName, ticket, setTicket,
    }),
    [draft, update, go, next, back, reset, fromReview, ocrFilled, returningName, ticket],
  );

  const Current = SCREENS[screen];
  const t = (k: string, v?: Record<string, number>) => translate(lang, k, v);
  // Offline also blocks the screensaver once masters are loaded, so no visitor starts a form that can't be sent.
  const blocked = !kioskEnrolled() ? "notEnrolled" : offline && (atSaver || !options) ? "offline" : !options ? "loading" : null;

  return (
    <LangContext.Provider value={{ lang, setLang }}>
      <FlowContext.Provider value={flow}>
        <div className="viewport">
          <div className="stage" style={{ width: W, height: H, transform: `translate(-50%, -50%) scale(${scale})` }}>
            {blocked ? (
              <div className="kiosk-blocked">
                {blocked !== "loading" && (
                  <>
                    <img src="/logo-djp.png" alt="Kementerian Keuangan · Direktorat Jenderal Pajak" className="logo-lg" />
                    <div className="kiosk-blocked-body" role="alert">
                      <span className="kiosk-blocked-ico" aria-hidden="true">
                        {blocked === "offline" ? <ServerOff size={88} strokeWidth={1.75} /> : <MonitorX size={88} strokeWidth={1.75} />}
                      </span>
                      <h1>{t(`kiosk.${blocked}`)}</h1>
                      <p>{t(`kiosk.${blocked}Sub`)}</p>
                    </div>
                    {blocked === "offline" && (
                      <p className="kiosk-blocked-retry" role="status"><span className="kiosk-dots" aria-hidden="true"><i /><i /><i /></span>{t("kiosk.offlineRetry")}</p>
                    )}
                  </>
                )}
              </div>
            ) : (
              <OptionsContext.Provider value={options}>
                <KioskCrashGuard>
                  <Current key={screen} />
                </KioskCrashGuard>
              </OptionsContext.Provider>
            )}
            {idleLeft !== null && (
              <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="idle-title">
                <div className="modal">
                  <div className="idle-count">{idleLeft}</div>
                  <h2 id="idle-title">{t("idle.title")}</h2>
                  <p>{t("idle.sub", { s: idleLeft })}</p>
                  <div className="modal-actions">
                    <button className="btn ghost" onClick={reset}>{t("idle.end")}</button>
                    <button className="btn primary" onClick={() => setIdleLeft(null)} autoFocus>{t("idle.stay")}</button>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      </FlowContext.Provider>
    </LangContext.Provider>
  );
}
