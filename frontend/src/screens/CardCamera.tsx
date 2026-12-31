import { useEffect, useRef, useState } from "react";
import { Camera, CameraOff, SwitchCamera } from "lucide-react";
import { useT } from "../i18n";
import { cameraIds, nextCamera, openCamera } from "../camera";

type CamState = "starting" | "live" | "unavailable";

/** Kiosk camera with a card-shaped guide; returns the frame as base64 JPEG (no data: prefix). */
export function CardCamera({ onCapture, busy }: { onCapture: (jpegBase64: string) => void; busy: boolean }) {
  const t = useT();
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const [cam, setCam] = useState<CamState>("starting");
  const [ids, setIds] = useState<string[]>([]);
  const [device, setDevice] = useState<string | undefined>(undefined); // undefined: the remembered/default camera

  useEffect(() => {
    let alive = true;
    if (!navigator.mediaDevices) return setCam("unavailable");
    setCam("starting");
    openCamera("card", device)
      .then(async (s) => {
        if (!alive) return s.getTracks().forEach((tr) => tr.stop());
        stream.current = s;
        if (video.current) video.current.srcObject = s;
        // "live" only once the first frame plays (onPlaying): an earlier capture would send an empty image
        setIds(await cameraIds());
      })
      .catch(() => alive && setCam("unavailable"));
    return () => {
      alive = false;
      stream.current?.getTracks().forEach((tr) => tr.stop()); // the camera never stays on after this screen
    };
  }, [device]);

  const capture = () => {
    const v = video.current!;
    const c = document.createElement("canvas");
    c.width = v.videoWidth;
    c.height = v.videoHeight;
    c.getContext("2d")!.drawImage(v, 0, 0);
    onCapture(c.toDataURL("image/jpeg", 0.92).split(",", 2)[1]);
  };

  if (cam === "unavailable")
    return (
      <div className="nocam card-cam">
        <CameraOff size={88} strokeWidth={1.4} />
        <b>{t("scan.noCam")}</b>
        <span>{t("scan.noCamSub")}</span>
      </div>
    );
  return (
    <div className="photo-stage">
      <div className="viewfinder card-cam">
        <video ref={video} autoPlay playsInline muted onPlaying={() => setCam("live")} />
        <div className="card-frame" />
      </div>
      <div className="cam-actions">
        {ids.length > 1 && (
          <button className="btn ghost cam-switch" disabled={cam !== "live" || busy} onClick={() => setDevice(nextCamera("card", ids, stream.current))}>
            <SwitchCamera size={32} /> {t("camera.switch")}
          </button>
        )}
        <button className="btn shutter" disabled={cam !== "live" || busy} onClick={capture}>
          <Camera size={40} /> {t("scan.capture")}
        </button>
      </div>
    </div>
  );
}
