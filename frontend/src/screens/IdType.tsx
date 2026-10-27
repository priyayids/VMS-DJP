import { Car, Globe, IdCard } from "lucide-react";
import { useT } from "../i18n";
import { useFlow } from "../flow";
import { NavFooter, OptionCard, Shell } from "../ui";
import type { IdType as T } from "../types";

const TYPES: { id: T; icon: typeof IdCard }[] = [
  { id: "KTP", icon: IdCard },
  { id: "SIM", icon: Car },
  { id: "PASPOR", icon: Globe },
];

export function IdType() {
  const t = useT();
  const { draft, update, go } = useFlow();

  const pick = (id: T) => {
    // Switching card type invalidates whatever the previous card filled in.
    if (draft.idType !== id) update({ idType: id, idNumber: "", name: "" });
    go("scan");
  };

  return (
    <Shell screen="idType" title={t("idType.title")} sub={t("idType.sub")} footer={<NavFooter hideNext />}>
      <div className="stack">
        {TYPES.map(({ id, icon: Icon }) => (
          <OptionCard
            key={id}
            wide
            on={draft.idType === id}
            onClick={() => pick(id)}
            icon={<Icon size={56} strokeWidth={1.6} />}
            title={t(`idType.${id}`)}
            hint={t(`idType.${id}.hint`)}
          />
        ))}
      </div>
    </Shell>
  );
}
