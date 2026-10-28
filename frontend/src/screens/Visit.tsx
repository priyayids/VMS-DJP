import { useState } from "react";
import { FileText, Handshake, MessageCircle, Plus, Wrench } from "lucide-react";
import { useT } from "../i18n";
import { useFlow } from "../flow";
import { Chip, ErrorText, Field, NavFooter, OptionCard, Req, Shell } from "../ui";
import { useOptions } from "../kioskData";
import { hasErrors, visitErrors } from "../validation";
import { today } from "../types";

const ICONS = [Handshake, Wrench, FileText, MessageCircle];

export function Visit() {
  const t = useT();
  const { draft, update, next } = useFlow();
  const { purposes, floors } = useOptions();
  const [tried, setTried] = useState(false);
  const [showDoc, setShowDoc] = useState(draft.docNumber !== "");
  const errors = tried ? visitErrors(draft) : {};

  const submit = () => {
    setTried(true);
    if (!hasErrors(visitErrors(draft))) next();
  };

  const fmt = (d: string) => new Date(d + "T00:00").toLocaleDateString("id-ID", { day: "numeric", month: "short" });

  return (
    <Shell screen="visit" title={t("visit.title")} footer={<NavFooter onNext={submit} />}>
      <section>
        <h2 className="label">{t("visit.purpose")} <Req /></h2>
        <div className="grid2">
          {purposes.map((p, i) => {
            const Icon = ICONS[i % ICONS.length];
            return (
              <OptionCard
                key={p.id}
                on={draft.purposeId === String(p.id)}
                onClick={() => update({ purposeId: String(p.id) })}
                icon={<Icon size={36} strokeWidth={1.8} />}
                title={p.name}
                hint={p.description ?? undefined}
              />
            );
          })}
        </div>
        <ErrorText code={errors.purposeId} />
      </section>

      <section>
        <h2 className="label">{t("visit.floor")} <Req /></h2>
        <div className="chips">
          {floors.map((f) => (
            <Chip key={f.id} on={draft.floorId === String(f.id)} onClick={() => update({ floorId: String(f.id) })}>
              {f.name}
            </Chip>
          ))}
        </div>
        <ErrorText code={errors.floorId} />
      </section>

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

      <Field required label={t("visit.details")} error={errors.details}>
        <textarea
          className="input area"
          rows={2}
          placeholder={t("visit.detailsPh")}
          value={draft.details}
          onChange={(e) => update({ details: e.target.value })}
        />
      </Field>

      {showDoc ? (
        <div className="reveal">
          <Field label={t("visit.doc")}>
            <input className="input" value={draft.docNumber} onChange={(e) => update({ docNumber: e.target.value })} />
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
