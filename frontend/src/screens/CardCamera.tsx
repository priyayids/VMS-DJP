import { useEffect, useRef, useState } from "react";
import { Camera, CameraOff } from "lucide-react";
import { useT } from "../i18n";

type CamState = "starting" | "live" | "unavailable";

/** Kiosk camera with a card-shaped guide; returns the frame as base64 JPEG (no data: prefix). */
export function CardCamera({ onCapture, busy }: { onCapture: (jpegBase64: string) => void; busy: boolean }) {
  const t = useT();
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const [cam, setCam] = useState<CamState>("starting");

  useEffect(() => {
    let alive = true;
    navigator.mediaDevices
      ?.getUserMedia({ video: { width: 1920, height: 1080 } })
      .then((s) => {
        if (!alive) return s.getTracks().forEach((tr) => tr.stop());
        stream.current = s;
        if (video.current) video.current.srcObject = s;
        setCam("live");
      })
      .catch(() => alive && setCam("unavailable"));
    if (!navigator.mediaDevices) setCam("unavailable");
    return () => {
      alive = false;
      stream.current?.getTracks().forEach((tr) => tr.stop()); // the camera never stays on after this screen
    };
  }, []);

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
        <video ref={video} autoPlay playsInline muted />
        <div className="card-frame" />
      </div>
      <button className="btn shutter" disabled={cam !== "live" || busy} onClick={capture}>
        <Camera size={40} /> {t("scan.capture")}
      </button>
    </div>
  );
}
