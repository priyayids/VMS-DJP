import { useT } from "../i18n";
import { useFlow } from "../flow";
import { NavFooter, OptionCard, Shell } from "../ui";
import type { IdType as T } from "../types";

const TYPES: T[] = ["KTP", "SIM", "NIP", "PASPOR", "LAINNYA"];
const CAMERA_ONLY: T[] = ["PASPOR", "LAINNYA"]; // the scanner only takes ID-1 cards

export function IdType() {
  const t = useT();
  const { draft, update, go } = useFlow();

  const pick = (id: T) => {
    // Switching card type invalidates whatever the previous card filled in.
    if (draft.idType !== id) update({ idType: id, idNumber: "", name: "", documentToken: null, returning: null });
    go("scan");
  };

  return (
    <Shell screen="idType" title={t("idType.title")} sub={t("idType.sub")} footer={<NavFooter hideNext />}>
      <div className="stack idtypes">
        {TYPES.map((id) => {
          const camera = CAMERA_ONLY.includes(id);
          return (
            <OptionCard
              key={id}
              wide
              on={draft.idType === id}
              onClick={() => pick(id)}
              icon={<span className={`card-art ${id.toLowerCase()}`} aria-hidden="true" />}
              title={t(`idType.${id}`)}
              hint={t(`idType.${id}.hint`)}
              tag={<span className={`pill ${camera ? "cam" : "scan"}`}>{t(camera ? "idType.photographed" : "idType.scanned")}</span>}
            />
          );
        })}
      </div>
    </Shell>
  );
}
