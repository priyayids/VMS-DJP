import { useEffect, useState } from "react";
import { useT } from "../i18n";
import { useFlow } from "../flow";
import { Shell } from "../ui";

const SECONDS = 30;
const STEPS = [
  ["ticket.step1", "ticket.step1.sub"],
  ["ticket.step2", "ticket.step2.sub"],
  ["ticket.step3", "ticket.step3.sub"],
] as const;

export function Ticket() {
  const t = useT();
  const { ticket, reset } = useFlow();
  const [left, setLeft] = useState(SECONDS);

  useEffect(() => {
    if (left <= 0) return reset();
    const id = setTimeout(() => setLeft(left - 1), 1000);
    return () => clearTimeout(id);
  }, [left, reset]);

  return (
    <Shell
      screen="ticket"
      title={t("ticket.title")}
      sub={t("ticket.sub")}
      footer={
        <>
          <div className="tk-timer">
            <span>{t("ticket.back", { s: left })}</span>
            <i aria-hidden="true"><em style={{ width: `${(left / SECONDS) * 100}%` }} /></i>
          </div>
          <button className="btn primary tk-done" onClick={reset}>{t("ticket.done")}</button>
        </>
      }
    >
      <section className="card tk" aria-label={t("ticket.label")}>
        <span>{t("ticket.label")}</span>
        <b>{ticket}</b>
      </section>
      <section className="card">
        <h2 className="tk-h">{t("ticket.next")}</h2>
        <ol className="tk-steps">
          {STEPS.map(([title, sub], i) => (
            <li key={title}>
              <span aria-hidden="true">{i + 1}</span>
              <div>
                <b>{t(title)}</b>
                <p>{t(sub)}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>
    </Shell>
  );
}
