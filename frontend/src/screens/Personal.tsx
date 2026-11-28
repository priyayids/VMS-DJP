import { useEffect, useRef, useState } from "react";
import { AlertTriangle, FastForward, Hand } from "lucide-react";
import { useT } from "../i18n";
import { useFlow } from "../flow";
import { Field, NavFooter, Shell } from "../ui";
import { cleanIdNumber, cleanPhone, hasErrors, ID_MAX, idNumberError, MAX, personalErrors } from "../validation";
import { companies, lookupReturning } from "../api/kiosk";
import { useIdTypeId, useOptions } from "../kioskData";
import { emptyDevice, firstName, today } from "../types";

const UNSURE = ["nik_dob_mismatch", "nik_invalid", "nik_uncertain", "nip_invalid", "mrz_check_failed", "id_number_not_found"];
const LOW = 0.8; // below this OCR confidence the field is highlighted for the visitor to check

export function Personal() {
  const t = useT();
  const options = useOptions();
  const typeId = useIdTypeId();
  const { draft, update, next, go, ocrFilled, returningName, setReturningName } = useFlow();
  const [tried, setTried] = useState(false);
  const [suggest, setSuggest] = useState<string[]>([]);
  // Typed ID number -> stored details, like a scanned card. A number the scan already looked up is not asked again:
  // an uncertain read must not fill in someone else's data; a number the visitor corrects is.
  const [lookup, setLookup] = useState<"idle" | "checking" | "found" | "new">(draft.returning ? "found" : "idle");
  const checked = useRef(ocrFilled || draft.returning ? draft.idNumber : "");
  const current = useRef(draft.idNumber);
  current.current = draft.idNumber;
  const idInput = useRef<HTMLInputElement>(null);
  const errors = tried ? personalErrors(draft) : {};
  const numericId = draft.idType === "KTP" || draft.idType === "SIM" || draft.idType === "NIP";
  const maxLen = ID_MAX[draft.idType ?? "KTP"];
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

  useEffect(() => {
    const n = draft.idNumber;
    if (!draft.idType || n === checked.current) return;
    if (idNumberError(draft)) return setLookup("idle"); // only a complete, well-formed number is looked up
    setLookup("checking");
    const timer = setTimeout(() => {
      lookupReturning(typeId(draft.idType!), n)
        .then((ret) => {
          if (current.current !== n) return; // the visitor kept typing: this answer is for an old number
          checked.current = n;
          if (!ret) return setLookup("new");
          update({ returning: ret, name: ret.name, phone: ret.phone ?? "", email: ret.email ?? "", company: ret.company ?? "", photo: ret.face_photo ?? draft.photo });
          setReturningName(firstName(ret.name));
          setLookup("found");
        })
        .catch(() => setLookup("idle")); // offline or refused: the visitor simply fills the form
    }, 300);
    return () => clearTimeout(timer);
  }, [draft.idType, draft.idNumber]);

  // "Not me": a mistyped or someone else's number. Clear what was filled in, and the number, and start over.
  const notMe = () => {
    update({
      idNumber: "", name: "", phone: "", email: "", company: "", returning: null,
      ...(draft.photo === draft.returning?.face_photo ? { photo: null } : {}),
    });
    setReturningName(null);
    checked.current = "";
    setLookup("idle");
    idInput.current?.focus();
  };

  const submit = () => {
    setTried(true);
    if (hasErrors(personalErrors(draft))) return;
    // The card photo was skipped for a number on file; a different number now needs its own card image.
    if (!draft.documentToken && !draft.returning?.has_id_card) return go("scan");
    next();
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
      escort: last.escort, // linked to a visitor record; an old typed-in pendamping is picked again
      seksiPkl: has(options.seksi_pkl, last.seksi_staff_id) ? String(last.seksi_staff_id) : "",
    });
    // Something from the last visit that can't be reused (a deactivated master, an old typed-in pendamping, a
    // Seksi PERKASA no longer approving): stop on that step instead of failing at submit.
    const visitOk = has(options.purposes, last.purpose_id) && has(options.floors, last.floor_id);
    const devicesOk = !last.devices.length || (last.escort !== null && has(options.seksi_pkl, last.seksi_staff_id));
    go(!visitOk ? "visit" : !devicesOk ? "devices" : "review");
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
        {/* first: the number decides whether the rest is already known */}
        <Field required label={t(`f.idNumber.${draft.idType ?? "KTP"}`)} badge={badge("id_number")} error={errors.idNumber}>
          <input
            ref={idInput}
            className={`input mono${ocrFilled ? " from-card" : ""}${unsure("id_number") ? " field-warn" : ""}`}
            value={draft.idNumber}
            inputMode={numericId ? "numeric" : "text"}
            autoComplete="off"
            onChange={(e) => {
              update({
                idNumber: cleanIdNumber(draft.idType, e.target.value).slice(0, maxLen), // capped after cleaning: a pasted "3175 0411 …" keeps all digits
                // A different number is a different person: never keep the card owner's stored contact or last visit.
                ...(draft.returning
                  ? { returning: null, name: "", phone: "", email: "", company: "", ...(draft.photo === draft.returning.face_photo ? { photo: null } : {}) }
                  : {}),
              });
              if (draft.returning) setReturningName(null);
            }}
          />
          {lookup !== "idle" && (
            <span className={`lookup ${lookup}`} role="status">
              {lookup === "checking" ? t("personal.checking") : lookup === "found" ? t("personal.found") : t("personal.isNew")}
              {lookup === "found" && <button type="button" className="link" onClick={notMe}>{t("personal.notMe")}</button>}
            </span>
          )}
        </Field>
        <Field required label={t("f.name")} badge={badge("name")} error={errors.name}>
          <input
            className={`input${ocrFilled ? " from-card" : ""}${unsure("name") ? " field-warn" : ""}`}
            value={draft.name}
            maxLength={MAX.name}
            autoComplete="off"
            onChange={(e) => update({ name: e.target.value.toUpperCase() })}
          />
        </Field>
        <Field required label={t("f.phone")} error={errors.phone}>
          <input
            className="input"
            value={draft.phone}
            inputMode="tel"
            autoComplete="off"
            onChange={(e) => update({ phone: cleanPhone(e.target.value) })} // no maxLength: it would cut a pasted +62 number before cleaning
          />
        </Field>
        <Field required label={t("f.email")} error={errors.email}>
          <input
            className="input"
            type="email"
            value={draft.email}
            maxLength={MAX.email}
            autoComplete="off"
            onChange={(e) => update({ email: e.target.value.trim() })}
          />
        </Field>
        <Field required label={t("f.company")} error={errors.company}>
          <input
            className="input"
            list="company-suggest"
            value={draft.company}
            maxLength={MAX.company}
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
