import { useEffect, useState } from "react";
import { AlertTriangle, FastForward, Hand } from "lucide-react";
import { useT } from "../i18n";
import { useFlow } from "../flow";
import { Field, NavFooter, Shell } from "../ui";
import { hasErrors, personalErrors } from "../validation";
import { companies } from "../api/kiosk";
import { useOptions } from "../kioskData";
import { emptyDevice, today } from "../types";

const UNSURE = ["nik_dob_mismatch", "nik_invalid", "nik_uncertain", "mrz_check_failed", "id_number_not_found"];
const LOW = 0.8; // below this OCR confidence the field is highlighted for the visitor to check

export function Personal() {
  const t = useT();
  const options = useOptions();
  const { draft, update, next, go, ocrFilled, returningName } = useFlow();
  const [tried, setTried] = useState(false);
  const [suggest, setSuggest] = useState<string[]>([]);
  const errors = tried ? personalErrors(draft) : {};
  const numericId = draft.idType === "KTP" || draft.idType === "SIM" || draft.idType === "NIP";
  const maxLen = draft.idType === "NIP" ? 18 : draft.idType === "PASPOR" ? 9 : draft.idType === "LAINNYA" ? 30 : 16;
  const unsure = (key: "name" | "id_number") =>
    ocrFilled && ((draft.ocrConfidence[key] ?? 1) < LOW || (key === "id_number" && draft.ocrWarnings.some((w) => UNSURE.includes(w))));
  const badge = (key: "name" | "id_number") => (ocrFilled ? (unsure(key) ? t("personal.check") : t("personal.fromCard")) : undefined);
  const last = draft.returning?.last_visit;

  // Company autocomplete: the same company typed five ways is what made legacy reports unreliable.
  useEffect(() => {
    const q = draft.company.trim();
    if (q.length < 2) return setSuggest([]);
    const id = setTimeout(() => companies(q).then((r) => setSuggest(r.map((c) => c.name))).catch(() => setSuggest([])), 300);
    return () => clearTimeout(id);
  }, [draft.company]);

  const submit = () => {
    setTried(true);
    if (!hasErrors(personalErrors(draft))) next();
  };

  // Fast lane: half of all visits are the same technicians coming back; reuse their last visit and jump to the summary.
  const fastLane = () => {
    setTried(true);
    if (!last || hasErrors(personalErrors(draft))) return;
    const has = (list: { id: number }[], id: number | null) => id !== null && list.some((x) => x.id === id);
    update({
      purposeId: has(options.purposes, last.purpose_id) ? String(last.purpose_id) : "",
      floorId: has(options.floors, last.floor_id) ? String(last.floor_id) : "",
      details: last.details,
      multiDay: false,
      startDate: today(),
      endDate: today(),
      bringsDevices: last.devices.length > 0,
      devices: last.devices.length ? last.devices.map((d) => ({ ...d })) : [emptyDevice()],
      staffId: has(options.escort_staff, last.escort_staff_id) ? String(last.escort_staff_id) : "",
      seksiPkl: has(options.seksi_pkl, last.seksi_pkl_user_id) ? String(last.seksi_pkl_user_id) : "",
    });
    // A master deactivated since the last visit: let the visitor pick again instead of failing at submit.
    go(has(options.purposes, last.purpose_id) && has(options.floors, last.floor_id) ? "review" : "visit");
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
      {ocrFilled && (unsure("name") || unsure("id_number")) && (
        <div className="notice warn">
          <AlertTriangle size={32} /> <span>{t("personal.warn")}</span>
        </div>
      )}
      <div className="card">
        <Field label={t("f.name")} badge={badge("name")} error={errors.name}>
          <input
            className={`input${ocrFilled ? " from-card" : ""}${unsure("name") ? " field-warn" : ""}`}
            value={draft.name}
            autoComplete="off"
            onChange={(e) => update({ name: e.target.value.toUpperCase() })}
          />
        </Field>
        <Field label={t(`f.idNumber.${draft.idType ?? "KTP"}`)} badge={badge("id_number")} error={errors.idNumber}>
          <input
            className={`input mono${ocrFilled ? " from-card" : ""}${unsure("id_number") ? " field-warn" : ""}`}
            value={draft.idNumber}
            inputMode={numericId ? "numeric" : "text"}
            maxLength={maxLen}
            autoComplete="off"
            onChange={(e) =>
              update({
                idNumber: numericId ? e.target.value.replace(/\D/g, "") : e.target.value.toUpperCase(),
                // A different number is a different person: never keep the card owner's stored contact or last visit.
                ...(draft.returning ? { returning: null, ...(draft.keepContact ? { keepContact: false, phone: "", email: "" } : {}) } : {}),
              })
            }
          />
        </Field>
        <Field label={t("f.phone")} badge={draft.keepContact ? t("personal.keptContact") : undefined} error={errors.phone}>
          <input
            className="input"
            value={draft.phone}
            inputMode="tel"
            readOnly={draft.keepContact}
            autoComplete="off"
            onChange={(e) => update({ phone: e.target.value.replace(/[^\d+]/g, "") })}
          />
        </Field>
        <Field label={t("f.email")} badge={draft.keepContact ? t("personal.keptContact") : undefined} error={errors.email}>
          <input
            className="input"
            type={draft.keepContact ? "text" : "email"}
            value={draft.email}
            readOnly={draft.keepContact}
            autoComplete="off"
            onChange={(e) => update({ email: e.target.value.trim() })}
          />
        </Field>
        {draft.keepContact && (
          <button className="link" onClick={() => update({ keepContact: false, phone: "", email: "" })}>
            {t("personal.changeContact")}
          </button>
        )}
        <Field label={t("f.company")} error={errors.company}>
          <input
            className="input"
            list="company-suggest"
            value={draft.company}
            autoComplete="off"
            onChange={(e) => update({ company: e.target.value })}
          />
          <datalist id="company-suggest">{suggest.map((c) => <option key={c} value={c} />)}</datalist>
        </Field>
      </div>
      {last && (
        <div className="card fast-lane">
          <div>
            <h2>{t("personal.fastTitle")}</h2>
            <p className="muted">{t("personal.fastSub")}</p>
          </div>
          <button className="btn primary" onClick={fastLane}>
            <FastForward size={32} /> {t("personal.fastYes")}
          </button>
        </div>
      )}
    </Shell>
  );
}
