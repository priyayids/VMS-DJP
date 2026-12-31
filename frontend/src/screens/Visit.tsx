import { useEffect, useState } from "react";
import { Plus } from "lucide-react";
import { useT } from "../i18n";
import { useFlow } from "../flow";
import { Chip, Field, NavFooter, Req, Select, Shell } from "../ui";
import { useOptions } from "../kioskData";
import { hasErrors, MAX, visitErrors } from "../validation";
import { today } from "../types";

// "Lainnya" / "Lain-lain" is the fallback: always last, whatever the Master Data order (stable sort keeps the rest).
const isOther = (name: string) => /^lain(nya|-lain| lain)?$/i.test(name.trim());
const lastIfOther = <T extends { name: string }>(items: T[]) => [...items].sort((a, b) => Number(isOther(a.name)) - Number(isOther(b.name)));

export function Visit() {
  const t = useT();
  const { draft, update, next } = useFlow();
  const { purposes, floors } = useOptions();
  const [tried, setTried] = useState(false);
  const [showDoc, setShowDoc] = useState(draft.docNumber !== "");
  const errors = tried ? visitErrors(draft) : {};
  // Most visitors go to the Data Center floor: preset the first floor in Master Data order (put it first there).
  useEffect(() => {
    if (!draft.floorId && floors.length) update({ floorId: String(floors[0].id) });
  }, [draft.floorId, floors, update]);

  const submit = () => {
    setTried(true);
    if (!hasErrors(visitErrors(draft))) next();
  };

  const fmt = (d: string) => new Date(d + "T00:00").toLocaleDateString("id-ID", { day: "numeric", month: "short" });

  return (
    <Shell screen="visit" title={t("visit.title")} footer={<NavFooter onNext={submit} />}>
      {/* A dropdown, as staff asked: 17 cards took most of the screen */}
      <Field required label={t("visit.purpose")} error={errors.purposeId}>
        <Select value={draft.purposeId} onChange={(v) => update({ purposeId: v })} placeholder={t("visit.choosePurpose")}
          options={lastIfOther(purposes).map((p) => ({ value: String(p.id), label: p.name }))} />
      </Field>

      <Field required label={t("visit.floor")} error={errors.floorId}>
        <Select value={draft.floorId} onChange={(v) => update({ floorId: v })} placeholder={t("visit.chooseFloor")}
          options={floors.map((f) => ({ value: String(f.id), label: f.name }))} />
      </Field>

      <section>
        <h2 className="label">{t("visit.date")} <Req /></h2>
        <div className="chips">
          <Chip on={!draft.multiDay} onClick={() => update({ multiDay: false, startDate: today(), endDate: today() })}>
            {t("visit.today")} · {fmt(today())}
          </Chip>
          <Chip on={draft.multiDay} onClick={() => update({ multiDay: true })}>
            {t("visit.multi")}
          </Chip>
        </div>
        {draft.multiDay && (
          <div className="date-range reveal">
            <Field label={t("visit.from")}>
              <input
                className="input"
                type="date"
                min={today()}
                value={draft.startDate}
                onChange={(e) => update({ startDate: e.target.value })}
              />
            </Field>
            <Field required label={t("visit.to")} error={errors.endDate}>
              <input
                className="input"
                type="date"
                min={draft.startDate}
                value={draft.endDate}
                onChange={(e) => update({ endDate: e.target.value })}
              />
            </Field>
          </div>
        )}
      </section>

      <Field required label={t("visit.details")} error={errors.details} count={{ used: draft.details.length, max: MAX.details }}>
        <textarea
          className="input area"
          rows={2}
          placeholder={t("visit.detailsPh")}
          value={draft.details}
          maxLength={MAX.details}
          onChange={(e) => update({ details: e.target.value })}
        />
      </Field>

      {showDoc ? (
        <div className="reveal">
          <Field label={t("visit.doc")}>
            <input className="input" value={draft.docNumber} maxLength={MAX.docNumber} onChange={(e) => update({ docNumber: e.target.value })} />
          </Field>
        </div>
      ) : (
        <button className="link" onClick={() => setShowDoc(true)}>
          <Plus size={28} /> {t("visit.addDoc")}
        </button>
      )}
    </Shell>
  );
}
