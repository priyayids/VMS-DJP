import { useEffect, useRef, useState } from "react";
import { Camera, CameraOff, RotateCcw, SwitchCamera } from "lucide-react";
import { useT } from "../i18n";
import { cameraIds, nextCamera, openCamera } from "../camera";
import { useFlow } from "../flow";
import { NavFooter, Shell } from "../ui";
import { readCard } from "../api/kiosk";
import { useOptions } from "../kioskData";
import { CardCamera } from "./CardCamera";

type CamState = "starting" | "live" | "unavailable";

export function Photo() {
  const t = useT();
  const { draft, update, next } = useFlow();
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const [cam, setCam] = useState<CamState>("starting");
  const [count, setCount] = useState(0);
  const [tried, setTried] = useState(false);
  const { id_types } = useOptions();
  // The ID card behind this visit: just captured, or the one on file for a returning visitor (kept unless retaken).
  const cardShown = draft.cardPhoto ?? (draft.documentToken ? null : draft.returning?.id_card_photo ?? null);
  const [cardCam, setCardCam] = useState(false);
  const [cardBusy, setCardBusy] = useState(false);
  const [cardErr, setCardErr] = useState(false);
  const recapture = async (b64: string) => {
    setCardBusy(true);
    setCardErr(false);
    try {
      const typeId = id_types.find((x) => x.code === draft.idType)!.id;
      const r = await readCard({ id_type_id: typeId, source: "CAMERA", images: [b64], ocr: false });
      if (!mounted.current) return; // reset meanwhile: this token must not reach the next visitor
      // the new image replaces the stored one for this and later visits (owner's ruling 2026-12-31)
      update({ documentToken: r.document_token, cardPhoto: r.card_photo });
      setCardCam(false);
    } catch {
      if (mounted.current) setCardErr(true);
    } finally {
      if (mounted.current) setCardBusy(false);
    }
  };

  const stop = () => {
    stream.current?.getTracks().forEach((tr) => tr.stop());
    stream.current = null;
  };

  const mounted = useRef(false);

  const [ids, setIds] = useState<string[]>([]);

  const start = async (deviceId?: string) => {
    setCam("starting");
    try {
      const s = await openCamera("face", deviceId);
      if (!mounted.current) return s.getTracks().forEach((tr) => tr.stop()); // screen left while permission was pending
      stop(); // two overlapping starts (StrictMode, fast retake) must not leave an orphan stream
      stream.current = s;
      if (video.current) video.current.srcObject = s;
      setCam("live");
      setIds(await cameraIds());
    } catch {
      if (mounted.current) setCam("unavailable");
    }
  };

  const switchCamera = () => {
    const next = nextCamera("face", ids, stream.current);
    if (next) {
      stop();
      start(next);
    }
  };

  useEffect(() => {
    mounted.current = true;
    if (!draft.photo) start();
    return () => {
      mounted.current = false;
      stop(); // camera must never stay on after leaving this screen
    };
  }, []);

  // The <video> remounts after a retake, so (re)attach the stream whenever it is visible.
  useEffect(() => {
    if (cam === "live" && !draft.photo && video.current && stream.current) video.current.srcObject = stream.current;
  }, [cam, draft.photo]);

  useEffect(() => {
    if (count === 0) return;
    const id = setTimeout(() => {
      if (count > 1) return setCount(count - 1);
      setCount(0);
      const v = video.current!;
      const c = document.createElement("canvas");
      const side = Math.min(v.videoWidth, v.videoHeight);
      c.width = c.height = 480;
      const g = c.getContext("2d")!;
      g.translate(480, 0);
      g.scale(-1, 1); // store what the visitor saw (mirrored preview)
      g.drawImage(v, (v.videoWidth - side) / 2, (v.videoHeight - side) / 2, side, side, 0, 0, 480, 480);
      update({ photo: c.toDataURL("image/jpeg", 0.85) });
      stop();
    }, 800);
    return () => clearTimeout(id);
  }, [count, update]);

  const retake = () => {
    update({ photo: null });
    start();
  };

  const submit = () => {
    setTried(true);
    if (draft.photo) next();
  };

  return (
    <Shell screen="photo" title={t("photo.title")} sub={t("photo.sub")} footer={<NavFooter onNext={submit} />}>
      <div className="photo-stage">
        <div className={`viewfinder${draft.photo ? " captured" : ""}${tried && !draft.photo ? " invalid" : ""}`}>
          {draft.photo ? (
            <img src={draft.photo} alt="" />
          ) : cam === "unavailable" ? (
            <div className="nocam">
              <CameraOff size={88} strokeWidth={1.4} />
              <b>{t("photo.noCam")}</b>
              <span>{t("photo.noCamSub")}</span>
            </div>
          ) : (
            <>
              <video ref={video} autoPlay playsInline muted />
              <div className="oval" />
              {count > 0 && <div className="countdown" key={count}>{count}</div>}
            </>
          )}
        </div>
        {draft.photo ? (
          <button className="btn ghost wide" onClick={retake}>
            <RotateCcw size={32} /> {t("photo.retake")}
          </button>
        ) : cam === "unavailable" ? (
          <button className="btn ghost wide" onClick={next}>
            {t("photo.skip")}
          </button>
        ) : (
          <div className="cam-actions">
            {ids.length > 1 && (
              <button className="btn ghost cam-switch" disabled={cam !== "live" || count > 0} onClick={switchCamera}>
                <SwitchCamera size={32} /> {t("camera.switch")}
              </button>
            )}
            <button className="btn shutter" disabled={cam !== "live" || count > 0} onClick={() => setCount(3)}>
              <Camera size={40} /> {t("photo.take")}
            </button>
          </div>
        )}
      </div>
      {cardShown && (
        <section className="card-review">
          <h2 className="label">{t("photo.card")}</h2>
          {cardCam ? (
            <CardCamera onCapture={recapture} busy={cardBusy} />
          ) : (
            <>
              <img src={cardShown} alt={t("photo.card")} />
              <button className="btn ghost wide" onClick={() => { stop(); setCardCam(true); }}>
                <RotateCcw size={32} /> {t("photo.cardRetake")}
              </button>
            </>
          )}
          {cardErr && <p className="field-error" role="alert">{t("photo.cardFailed")}</p>}
        </section>
      )}
    </Shell>
  );
}
