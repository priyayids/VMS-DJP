import { useEffect, useRef, useState } from "react";
import { Check, Search, UserRound, X } from "lucide-react";
import { useT } from "../i18n";
import { useFlow } from "../flow";
import { ErrorText, Field, NavFooter, Shell } from "../ui";
import { buildingCard, type BuildingCard } from "../api/kiosk";
import { ApiError } from "../api/client";
import { useOptions } from "../kioskData";
import { firstName } from "../types";

const ERRORS: Record<string, string> = {
  badge_not_found: "badge.notFound",
  rate_limited: "badge.tooMany",
  building_unavailable: "badge.unavailable",
};

/** Kartu Visitor: the visitor types the number on the badge the building lobby gave them, confirms the name found
 *  there, and goes on to the form filled with our data (a returning visitor) or the building's (a new one). */
export function Badge() {
  const t = useT();
  const { building_badge_prefix: prefix, id_types } = useOptions();
  const { update, go, setOcrFilled, setReturningName } = useFlow();
  const [number, setNumber] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [card, setCard] = useState<BuildingCard | null>(null);
  const alive = useRef(true); // an answer arriving after the idle reset must not reach the next visitor
  useEffect(() => {
    alive.current = true;
    return () => void (alive.current = false);
  }, []);

  const find = async () => {
    if (busy) return;
    if (!number) return setError("badge.empty");
    setBusy(true);
    setError("");
    try {
      const found = await buildingCard(number);
      if (alive.current) setCard(found);
    } catch (e) {
      if (alive.current) setError(ERRORS[e instanceof ApiError ? e.code : ""] ?? "badge.unavailable");
    } finally {
      if (alive.current) setBusy(false);
    }
  };

  const yes = () => {
    if (!card) return;
    const ret = card.returning;
    const code = id_types.find((x) => x.id === card.id_type_id)?.code ?? "LAINNYA";
    update({
      idType: code,
      idNumber: card.id_number,
      name: card.name.toUpperCase(), // as the kiosk form stores names
      phone: ret?.phone ?? card.phone ?? "",
      email: ret?.email ?? "",
      company: ret?.company ?? card.company ?? "",
      photo: ret?.face_photo ?? card.face_photo,
      returning: ret,
      documentToken: card.document_token,
      cardPhoto: card.card_photo,
      entryMode: "BUILDING",
      ocrConfidence: {},
      ocrWarnings: [],
    });
    setOcrFilled(false);
    setReturningName(ret ? firstName(ret.name) : null);
    // No ID card image from either side: Scan photographs it for the archive only (entry mode BUILDING), then the form.
    go(card.document_token || ret?.has_id_card ? "personal" : "scan");
  };

  // "Not me": back to choosing the card, nothing of this badge kept.
  const no = () => {
    setCard(null);
    setNumber("");
    go("idType");
  };

  if (card) {
    return (
      <Shell screen="badge" title={t("badge.confirmTitle")} sub={t("badge.confirmSub")} footer={<NavFooter hideNext />}>
        <div className="fail-card">
          <UserRound size={72} strokeWidth={1.6} />
          <p className="confirm-name">{card.lobby_name}</p>
          <button className="btn primary" onClick={yes}>
            <Check size={32} /> {t("badge.yes")}
          </button>
          <button className="btn ghost wide" onClick={no}>
            <X size={32} /> {t("badge.no")}
          </button>
        </div>
      </Shell>
    );
  }

  return (
    <Shell
      screen="badge"
      title={t("badge.title")}
      sub={t("badge.sub")}
      footer={<NavFooter onNext={find} busy={busy} nextLabel={busy ? t("badge.checking") : t("badge.find")} />}
    >
      <div className="card">
        <Field required label={t("badge.number")}>
          <span className="badge-entry">
            <span className="prefix" aria-hidden="true">{prefix}</span>
            <input
              className="input mono"
              value={number}
              inputMode="numeric"
              autoComplete="off"
              autoFocus
              aria-label={`${t("badge.number")} ${prefix}`}
              onChange={(e) => {
                setNumber(e.target.value.replace(/\D/g, "").slice(0, 4));
                setError("");
              }}
              onKeyDown={(e) => e.key === "Enter" && find()}
            />
          </span>
        </Field>
        <ErrorText code={error} />
      </div>
      <p className="muted"><Search size={22} /> {t("badge.hint", { p: prefix ?? "" })}</p>
    </Shell>
  );
}
