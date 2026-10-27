import { useState } from "react";
import { Hand } from "lucide-react";
import { useT } from "../i18n";
import { useFlow } from "../flow";
import { Field, NavFooter, Shell } from "../ui";
import { hasErrors, personalErrors } from "../validation";

export function Personal() {
  const t = useT();
  const { draft, update, next, ocrFilled, returningName } = useFlow();
  const [tried, setTried] = useState(false);
  const errors = tried ? personalErrors(draft) : {};
  const fromCard = ocrFilled ? t("personal.fromCard") : undefined;
  const numericId = draft.idType !== "PASPOR";

  const submit = () => {
    setTried(true);
    if (!hasErrors(personalErrors(draft))) next();
  };

  return (
    <Shell
      screen="personal"
      title={t("personal.title")}
      sub={ocrFilled ? t("personal.subOcr") : t("personal.subManual")}
      footer={<NavFooter onNext={submit} />}
    >
      {returningName && (
        <div className="notice">
          <Hand size={32} /> <span>{t("personal.welcomeBack", { name: returningName })}</span>
        </div>
      )}
      <div className="card">
        <Field label={t("f.name")} badge={fromCard} error={errors.name}>
          <input
            className={`input${ocrFilled ? " from-card" : ""}`}
            value={draft.name}
            autoComplete="off"
            onChange={(e) => update({ name: e.target.value.toUpperCase() })}
          />
        </Field>
        <Field label={t(`f.idNumber.${draft.idType ?? "KTP"}`)} badge={fromCard} error={errors.idNumber}>
          <input
            className={`input mono${ocrFilled ? " from-card" : ""}`}
            value={draft.idNumber}
            inputMode={numericId ? "numeric" : "text"}
            maxLength={numericId ? 16 : 9}
            autoComplete="off"
            onChange={(e) =>
              update({ idNumber: numericId ? e.target.value.replace(/\D/g, "") : e.target.value.toUpperCase() })
            }
          />
        </Field>
        <Field label={t("f.phone")} error={errors.phone}>
          <input
            className="input"
            value={draft.phone}
            inputMode="tel"
            autoComplete="off"
            onChange={(e) => update({ phone: e.target.value.replace(/[^\d+]/g, "") })}
          />
        </Field>
        <Field label={t("f.email")} error={errors.email}>
          <input
            className="input"
            type="email"
            value={draft.email}
            autoComplete="off"
            onChange={(e) => update({ email: e.target.value.trim() })}
          />
        </Field>
        <Field label={t("f.company")} error={errors.company}>
          <input className="input" value={draft.company} autoComplete="off" onChange={(e) => update({ company: e.target.value })} />
        </Field>
      </div>
    </Shell>
  );
}
