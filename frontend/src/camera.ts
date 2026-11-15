/** Kiosk cameras. A kiosk can have several (card and face); Chrome alone always opens its default, so the screens
 *  offer "Ganti kamera", and the camera last used for each purpose is remembered on this kiosk. */
export type CameraUse = "card" | "face";

const KEY = "djp-vms-camera:";
const SIZE: Record<CameraUse, MediaTrackConstraints> = {
  card: { width: 1920, height: 1080 },
  face: { width: 1280, height: 960 },
};

/** Opens the remembered camera for this use (or `deviceId`); if it is gone (unplugged), Chrome's default instead. */
export async function openCamera(use: CameraUse, deviceId?: string): Promise<MediaStream> {
  const wanted = deviceId ?? localStorage.getItem(KEY + use) ?? undefined;
  if (wanted) {
    try {
      return await navigator.mediaDevices.getUserMedia({ video: { ...SIZE[use], deviceId: { exact: wanted } } });
    } catch {
      localStorage.removeItem(KEY + use); // that camera is no longer there
    }
  }
  return navigator.mediaDevices.getUserMedia({ video: { ...SIZE[use], ...(use === "face" ? { facingMode: "user" } : {}) } });
}

/** The connected cameras (ids are only complete once a camera is open, so call this after openCamera). */
export async function cameraIds(): Promise<string[]> {
  const all = await navigator.mediaDevices.enumerateDevices();
  return all.filter((d) => d.kind === "videoinput" && d.deviceId).map((d) => d.deviceId);
}

/** The camera after the current one, remembered for this use so the next visitor starts with it. */
export function nextCamera(use: CameraUse, ids: string[], stream: MediaStream | null): string | undefined {
  if (ids.length < 2) return undefined;
  const current = stream?.getVideoTracks()[0]?.getSettings().deviceId;
  const next = ids[(ids.indexOf(current ?? "") + 1) % ids.length];
  localStorage.setItem(KEY + use, next);
  return next;
}
