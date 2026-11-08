import { useEffect, useState } from "react";
import { blobUrl } from "../api/client";

/** An authenticated image/PDF as an object URL (revoked on unmount). `path` null = don't load (e.g. not permitted). */
export function useBlobUrl(path: string | null): string | null {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!path) return setUrl(null);
    let alive = true;
    let made: string | null = null;
    blobUrl(path)
      .then((u) => (alive ? setUrl((made = u)) : URL.revokeObjectURL(u)))
      .catch(() => alive && setUrl(null));
    return () => {
      alive = false;
      if (made) URL.revokeObjectURL(made);
    };
  }, [path]);
  return url;
}

export async function openPdf(path: string): Promise<void> {
  const u = await blobUrl(path);
  window.open(u, "_blank", "noopener");
  setTimeout(() => URL.revokeObjectURL(u), 60_000);
}
