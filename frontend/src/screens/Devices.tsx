import { useState } from "react";
import { Laptop, Plus, Trash2, X } from "lucide-react";
import { useT } from "../i18n";
import { useFlow } from "../flow";
import { ErrorText, Field, NavFooter, OptionCard, PersonSearch, Select, Shell, Suggest } from "../ui";
import { searchPeople } from "../api/kiosk";
import { useOptions } from "../kioskData";
import { deviceErrors, hasErrors, MAX } from "../validation";
import { emptyDevice, type DeviceRow } from "../types";

export function Devices() {
  const t = useT();
  const { draft, update, next } = useFlow();
  const { device_types, device_brands, seksi_pkl } = useOptions();
  const [tried, setTried] = useState(false);
  const errors = tried ? deviceErrors(draft) : {};

  const setRow = (i: number, patch: Partial<DeviceRow>) =>
    update({ devices: draft.devices.map((r, j) => (j === i ? { ...r, ...patch } : r)) });

  const submit = () => {
    setTried(true);
    if (!hasErrors(deviceErrors(draft))) next();
  };

  return (
    <Shell screen="devices" title={t("dev.title")} sub={t("dev.sub")} footer={<NavFooter onNext={submit} />}>
      <div className="grid2">
        <OptionCard
          on={draft.bringsDevices === false}
          onClick={() => update({ bringsDevices: false })}
          icon={<X size={36} />}
          title={t("dev.no")}
        />
        <OptionCard
          on={draft.bringsDevices === true}
          onClick={() => update({ bringsDevices: true })}
          icon={<Laptop size={36} />}
          title={t("dev.yes")}
        />
      </div>
      <ErrorText code={errors.bringsDevices} />

      {draft.bringsDevices && (
        <div className="reveal stack">

          {draft.devices.map((row, i) => (
            <div className="card device" key={i}>
              <div className="device-head">
                <b>{t("dev.item", { n: i + 1 })}</b>
                {draft.devices.length > 1 && (
                  <button
                    className="link danger"
                    onClick={() => update({ devices: draft.devices.filter((_, j) => j !== i) })}
                  >
                    <Trash2 size={26} /> {t("dev.remove")}
                  </button>
                )}
              </div>
              <div className="grid2 tight">
                {/* free text with suggestions: a native <datalist> pops up outside the kiosk canvas at desktop size */}
                <Field required label={t("dev.type")} error={errors[`dev.${i}.type`]}>
                  <Suggest value={row.type} maxLength={MAX.deviceType} onChange={(v) => setRow(i, { type: v })} options={device_types.map((v) => v.name)} />
                </Field>
                <Field required label={t("dev.brand")} error={errors[`dev.${i}.brand`]}>
                  <Suggest value={row.brand} maxLength={MAX.deviceBrand} onChange={(v) => setRow(i, { brand: v })} options={device_brands.map((v) => v.name)} />
                </Field>
              </div>
              <Field required label={t("dev.purpose")} error={errors[`dev.${i}.purpose`]} count={{ used: row.purpose.length, max: MAX.devicePurpose }}>
                <textarea className="input area" rows={3} value={row.purpose} maxLength={MAX.devicePurpose} onChange={(e) => setRow(i, { purpose: e.target.value })} />
              </Field>
            </div>
          ))}

          <button className="btn ghost wide dashed" onClick={() => update({ devices: [...draft.devices, emptyDevice()] })}>
            <Plus size={32} /> {t("dev.add")}
          </button>

          <div className="card grid2 tight">
            <Field required label={t("dev.staff")} error={errors.escort}>
              <PersonSearch value={draft.escort} onChange={(p) => update({ escort: p })} search={searchPeople} />
            </Field>
            <Field required label={t("dev.seksi")} error={errors.seksiPkl}>
              <Select value={draft.seksiPkl} onChange={(v) => update({ seksiPkl: v })} placeholder={t("dev.choose")}
                options={seksi_pkl.map((s) => ({ value: String(s.id), label: s.name }))} />
            </Field>
          </div>
        </div>
      )}
    </Shell>
  );
}
