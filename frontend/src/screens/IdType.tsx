import { useT } from "../i18n";
import { useFlow } from "../flow";
import { NavFooter, OptionCard, Shell } from "../ui";
import { useOptions } from "../kioskData";
import type { IdType as T } from "../types";

// "Lainnya" is not offered (owner, 2026-11-28); the type stays for Kartu Visitor numbers that are not a NIK.
const TYPES: T[] = ["KTP", "SIM", "NIP", "PASPOR"];

export function IdType() {
  const t = useT();
  const { draft, update, go } = useFlow();
  const { building_badge_prefix } = useOptions();

  const pick = (id: T) => {
    // Switching card type (or leaving Kartu Visitor) invalidates whatever the previous card filled in.
    if (draft.idType !== id || draft.entryMode === "BUILDING")
      update({ idType: id, idNumber: "", name: "", documentToken: null, cardPhoto: null, returning: null, entryMode: "SCAN" });
    go("scan");
  };

  return (
    <Shell screen="idType" title={t("idType.title")} sub={t("idType.sub")} footer={<NavFooter hideNext />}>
      <div className="stack idtypes">
        {building_badge_prefix && (
          <OptionCard
            wide
            on={draft.entryMode === "BUILDING"}
            onClick={() => go("badge")}
            icon={<span className="card-art badge" aria-hidden="true" />}
            title={t("idType.BADGE")}
            hint={t("idType.BADGE.hint")}
          />
        )}
        {TYPES.map((id) => (
          <OptionCard
            key={id}
            wide
            on={draft.entryMode !== "BUILDING" && draft.idType === id}
            onClick={() => pick(id)}
            icon={<span className={`card-art ${id.toLowerCase()}`} aria-hidden="true" />}
            title={t(`idType.${id}`)}
            hint={t(`idType.${id}.hint`)}
          />
        ))}
      </div>
    </Shell>
  );
}
