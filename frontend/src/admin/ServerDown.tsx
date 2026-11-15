import { useCallback, useEffect, useState } from "react";
import { RotateCw, ServerOff } from "lucide-react";
import { Button } from "./ui";

const RETRY_MS = 5000;

/** Shown while the API can't be reached. Polls until it answers, then calls `onBack`. As `overlay` it sits over
 *  the open page, so nothing the user was typing is lost; otherwise it is a full page in the login layout. */
export function ServerDown({ onBack, overlay = false }: { onBack: () => void; overlay?: boolean }) {
  const [checking, setChecking] = useState(false);

  const check = useCallback(async () => {
    setChecking(true);
    try {
      const res = await fetch("/api/version", { cache: "no-store", signal: AbortSignal.timeout(4000) });
      if (res.ok) return onBack();
    } catch {
      /* still down */
    }
    setChecking(false);
  }, [onBack]);

  useEffect(() => {
    const t = setInterval(check, RETRY_MS);
    return () => clearInterval(t);
  }, [check]);

  const card = (
    <div className="a-modal a-alert warning" role="alertdialog" aria-modal={overlay} aria-labelledby="a-down-title" aria-describedby="a-down-text">
      <span className="a-alert-ico" aria-hidden="true"><ServerOff size={30} /></span>
      <h2 id="a-down-title">Server tidak dapat dihubungi</h2>
      <div className="a-alert-text" id="a-down-text">
        Layanan VMS sedang tidak tersedia. Halaman ini tersambung kembali otomatis begitu server aktif.
      </div>
      <Button kind="navy" icon={<RotateCw size={16} className={checking ? "a-spin" : undefined} />} disabled={checking} onClick={check}>
        {checking ? "Memeriksa…" : "Coba sekarang"}
      </Button>
      <span className="a-hint" role="status">Mencoba lagi setiap 5 detik. Jika berlanjut, hubungi administrator TI.</span>
    </div>
  );

  if (overlay) return <div className="a-overlay center">{card}</div>;
  return (
    <div className="a-login">
      <div className="a-login-art" aria-hidden="true">
        <svg viewBox="0 0 600 800" preserveAspectRatio="none">
          <path d="M-20 520 C 120 420, 260 640, 420 520 S 560 440, 640 520" />
          <path d="M-20 640 C 140 560, 280 760, 440 640 S 580 580, 640 660" />
        </svg>
        <div>
          <p>Direktorat Jenderal Pajak</p>
          <h2>Visitor Management System</h2>
        </div>
      </div>
      <div className="a-login-panel a-down">{card}</div>
    </div>
  );
}
