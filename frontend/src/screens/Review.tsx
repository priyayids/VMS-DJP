import { useEffect, useRef, useState, type ReactNode } from "react";
import { Pencil, Send } from "lucide-react";
import { useT } from "../i18n";
import { useFlow } from "../flow";
import { NavFooter, Shell } from "../ui";
import { registerVisit } from "../api/kiosk";
import { ApiError } from "../api/client";
import { nameOf, useIdTypeId, useOptions } from "../kioskData";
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
  const { purposes, floors, seksi_pkl } = useOptions();
  const typeId = useIdTypeId();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<"" | "network" | "expired" | "desk">("");
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true; // StrictMode remounts after the cleanup below: without this the ticket is never shown
    return () => void (mounted.current = false);
  }, []);
  const inFlight = useRef(false); // guards double taps before React re-renders the disabled button

  const fmt = (d: string) => new Date(d + "T00:00").toLocaleDateString("id-ID", { day: "numeric", month: "long", year: "numeric" });

  const submit = async () => {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setFailed("");
    try {
      const d = draft;
      const devices = d.bringsDevices ? d.devices : null;
      const { ticket_code } = await registerVisit({
        id_type_id: typeId(d.idType!), id_number: d.idNumber, name: d.name, company: d.company,
        phone: d.phone, email: d.email,
        purpose_id: Number(d.purposeId), floor_id: Number(d.floorId),
        start_date: d.startDate, end_date: d.multiDay ? d.endDate : d.startDate, details: d.details,
        document_number: d.docNumber || null, devices,
        escort_visitor_id: devices ? d.escort?.id ?? null : null, seksi_staff_id: devices ? Number(d.seksiPkl) : null,
        entry_mode: d.entryMode, document_token: d.documentToken!, // a kept photo from the record isn't uploaded again: the visit falls back to the visitor's latest one
        face_photo: d.photo && d.photo !== d.returning?.face_photo ? d.photo.split(",", 2)[1] : null,
      });
      if (!mounted.current) return; // the kiosk was reset meanwhile: never show this ticket to the next visitor
      setTicket(ticket_code);
      go("ticket");
    } catch (e) {
      if (!mounted.current) return;
      const code = e instanceof ApiError ? e.code : "network";
      // A master deactivated while the visitor was filling in: let them choose again.
      if (code === "invalid_reference") return go("visit");
      // The ID image token expired (or was used): the card has to be read again. Other rejections need a person.
      setFailed(code === "invalid_document" ? "expired" : code === "network" ? "network" : "desk");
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
          <Row k={t("visit.purpose")} v={nameOf(purposes, draft.purposeId)} />
          <Row k={t("visit.floor")} v={nameOf(floors, draft.floorId)} />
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
            <Row k={t("dev.staff")} v={draft.escort ? `${draft.escort.name} · ${draft.escort.id_type_name} ${draft.escort.id_number_masked}` : ""} />
            <Row k={t("dev.seksi")} v={nameOf(seksi_pkl, draft.seksiPkl)} />
          </div>
        ) : (
          <p className="muted">{t("review.none")}</p>
        )}
      </Section>

      {failed === "network" && (
        <p className="field-error big" role="alert">
          <Send size={24} /> {t("review.failed")}
        </p>
      )}
      {failed === "desk" && (
        <p className="field-error big" role="alert">
          <Send size={24} /> {t("review.desk")}
        </p>
      )}
      {failed === "expired" && (
        <p className="field-error big" role="alert">
          <Send size={24} /> {t("review.expired")}{" "}
          <button className="link" onClick={() => go("scan")}>{t("scan.retry")}</button>
        </p>
      )}
    </Shell>
  );
}
