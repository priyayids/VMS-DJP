import { useContext, useEffect, useState } from "react";
import { LangContext, useT } from "../i18n";
import { useFlow } from "../flow";
import { LangToggle } from "../ui";

export function Saver() {
  const t = useT();
  const { lang } = useContext(LangContext);
  const { go } = useFlow();
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(id);
  }, []);

  const locale = lang === "id" ? "id-ID" : "en-GB";

  return (
    <div className="saver" onClick={() => go("idType")}>
      <svg className="waves" viewBox="0 0 1080 1000" preserveAspectRatio="none" aria-hidden="true">
        <path d="M-60 420 C 200 260, 420 640, 700 440 S 1000 300, 1160 460" />
        <path d="M-60 600 C 240 480, 460 820, 760 620 S 1020 520, 1160 660" />
        <path d="M-60 800 C 280 700, 500 960, 800 800 S 1040 720, 1160 860" />
      </svg>
      <div className="saver-top">
        <img src="/logo-djp.png" alt="Kementerian Keuangan · Direktorat Jenderal Pajak" className="logo-lg" />
        <div className="clock">
          <b>{now.toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit" })}</b>
          <span>{now.toLocaleDateString(locale, { weekday: "long", day: "numeric", month: "long", year: "numeric" })}</span>
          <LangToggle />
        </div>
      </div>
      <div className="hero">
        <small>{t("saver.welcome")}</small>
        <h1>
          {t("saver.title1")}
          <br />
          <em>{t("saver.title2")}</em>
        </h1>
      </div>
      <button className="cta" onClick={(e) => (e.stopPropagation(), go("idType"))}>
        {t("saver.cta")}
      </button>
      <p className="prepare">
        {t("saver.prepare")} <span>KTP</span> / <span>SIM</span> / <span>{lang === "id" ? "Paspor" : "Passport"}</span>
      </p>
    </div>
  );
}
