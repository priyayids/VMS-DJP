import { useRef, useState, type ReactNode } from "react";
import { Pencil, Send } from "lucide-react";
import { useT } from "../i18n";
import { useFlow } from "../flow";
import { NavFooter, Shell } from "../ui";
import { floors, purposes, staff, submitVisit } from "../prototype/mockApi";
import type { Screen } from "../types";

function Section({ title, edit, children }: { title: string; edit: Screen; children: ReactNode }) {
  const t = useT();
  const { go } = useFlow();
  return (
    <section className="card review">
      <div className="review-head">
        <h2>{title}</h2>
        <button className="link" onClick={() => go(edit)}>
          <Pencil size={24} /> {t("review.edit")}
        </button>
      </div>
      {children}
    </section>
  );
}

const Row = ({ k, v }: { k: string; v: ReactNode }) => (
  <div className="kv">
    <span>{k}</span>
    <b>{v || "–"}</b>
  </div>
);

export function Review() {
  const t = useT();
  const { draft, go, setTicket } = useFlow();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const inFlight = useRef(false); // guards double taps before React re-renders the disabled button

  const label = (list: { id: string; label: string }[], id: string) => list.find((o) => o.id === id)?.label ?? "";
  const fmt = (d: string) => new Date(d + "T00:00").toLocaleDateString("id-ID", { day: "numeric", month: "long", year: "numeric" });

  const submit = async () => {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setFailed(false);
    try {
      const { ticket } = await submitVisit(draft);
      setTicket(ticket);
      go("ticket");
    } catch {
      setFailed(true);
      inFlight.current = false;
      setBusy(false);
    }
  };

  return (
    <Shell
      screen="review"
      title={t("review.title")}
      sub={t("review.sub")}
      footer={
        <NavFooter
          onNext={submit}
          busy={busy}
          nextLabel={busy ? t("review.sending") : t("review.submit")}
        />
      }
    >
      <Section title={t("step.personal")} edit="personal">
        <div className="review-person">
          <button className="avatar" onClick={() => go("photo")} aria-label={t("photo.retake")}>
            {draft.photo && <img src={draft.photo} alt="" />}
          </button>
          <div className="kvs">
            <Row k={t("f.name")} v={draft.name} />
            <Row k={t(`f.idNumber.${draft.idType ?? "KTP"}`)} v={draft.idNumber} />
            <Row k={t("f.phone")} v={draft.phone} />
            <Row k={t("f.email")} v={draft.email} />
            <Row k={t("f.company")} v={draft.company} />
          </div>
        </div>
      </Section>

      <Section title={t("step.visit")} edit="visit">
        <div className="kvs">
          <Row k={t("visit.purpose")} v={label(purposes(), draft.purposeId)} />
          <Row k={t("visit.floor")} v={label(floors(), draft.floorId)} />
          <Row
            k={t("visit.date")}
            v={draft.multiDay && draft.endDate !== draft.startDate ? `${fmt(draft.startDate)} – ${fmt(draft.endDate)}` : fmt(draft.startDate)}
          />
          <Row k={t("visit.details")} v={draft.details} />
          {draft.docNumber && <Row k={t("visit.doc")} v={draft.docNumber} />}
        </div>
      </Section>

      <Section title={t("dev.title")} edit="devices">
        {draft.bringsDevices ? (
          <div className="kvs">
            {draft.devices.map((d, i) => (
              <Row key={i} k={t("dev.item", { n: i + 1 })} v={`${d.type} · ${d.brand} — ${d.purpose}`} />
            ))}
            <Row k={t("dev.staff")} v={label(staff(), draft.staffId)} />
            <Row k={t("dev.seksi")} v={draft.seksiPkl} />
          </div>
        ) : (
          <p className="muted">{t("review.none")}</p>
        )}
      </Section>

      {failed && (
        <p className="field-error big" role="alert">
          <Send size={24} /> {t("review.failed")}
        </p>
      )}
    </Shell>
  );
}
