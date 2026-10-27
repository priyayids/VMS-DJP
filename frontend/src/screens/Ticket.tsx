import { useEffect, useState } from "react";
import QRCode from "qrcode";
import { useT } from "../i18n";
import { useFlow } from "../flow";

const SECONDS = 30;
const R = 26;
const C = 2 * Math.PI * R;

export function Ticket() {
  const t = useT();
  const { ticket, reset } = useFlow();
  const [left, setLeft] = useState(SECONDS);
  const [qr, setQr] = useState("");

  // QR carries only the ticket code — never personal data.
  useEffect(() => {
    if (ticket) QRCode.toString(ticket, { type: "svg", margin: 0, errorCorrectionLevel: "M", color: { dark: "#02275d" } }).then(setQr);
  }, [ticket]);

  useEffect(() => {
    if (left <= 0) return reset();
    const id = setTimeout(() => setLeft(left - 1), 1000);
    return () => clearTimeout(id);
  }, [left, reset]);

  return (
    <div className="ticket-screen">
      <div className="check" aria-hidden="true">
        <svg viewBox="0 0 84 84">
          <path d="M18 44 L36 60 L66 26" />
        </svg>
      </div>
      <h1>{t("ticket.title")}</h1>
      <p className="sub">{t("ticket.sub")}</p>
      <div className="tk">
        <div className="qr" aria-hidden="true" dangerouslySetInnerHTML={{ __html: qr }} />
        <small>{t("ticket.label")}</small>
        <b>{ticket}</b>
      </div>
      <p className="next-step" dangerouslySetInnerHTML={{ __html: t("ticket.next") }} />
      <div className="countdown-row">
        <svg viewBox="0 0 60 60" className="ring" aria-hidden="true">
          <circle cx="30" cy="30" r={R} className="track" />
          <circle
            cx="30"
            cy="30"
            r={R}
            className="fill"
            strokeDasharray={C}
            strokeDashoffset={C * (1 - left / SECONDS)}
            transform="rotate(-90 30 30)"
          />
        </svg>
        <span>{t("ticket.back", { s: left })}</span>
        <button className="btn primary small" onClick={reset}>
          {t("ticket.done")}
        </button>
      </div>
    </div>
  );
}
