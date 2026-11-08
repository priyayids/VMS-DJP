import { useState } from "react";
import { Laptop, Plus, Trash2, X } from "lucide-react";
import { useT } from "../i18n";
import { useFlow } from "../flow";
import { ErrorText, Field, NavFooter, OptionCard, Shell } from "../ui";
import { useOptions } from "../kioskData";
import { deviceErrors, hasErrors } from "../validation";
import { emptyDevice, type DeviceRow } from "../types";

export function Devices() {
  const t = useT();
  const { draft, update, next } = useFlow();
  const { device_types, device_brands, escort_staff, seksi_pkl } = useOptions();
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
          <datalist id="device-types">{device_types.map((v) => <option key={v.id} value={v.name} />)}</datalist>
          <datalist id="device-brands">{device_brands.map((v) => <option key={v.id} value={v.name} />)}</datalist>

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
                <Field required label={t("dev.type")} error={errors[`dev.${i}.type`]}>
                  <input className="input" list="device-types" value={row.type} onChange={(e) => setRow(i, { type: e.target.value })} />
                </Field>
                <Field required label={t("dev.brand")} error={errors[`dev.${i}.brand`]}>
                  <input className="input" list="device-brands" value={row.brand} onChange={(e) => setRow(i, { brand: e.target.value })} />
                </Field>
              </div>
              <Field required label={t("dev.purpose")} error={errors[`dev.${i}.purpose`]}>
                <input className="input" value={row.purpose} onChange={(e) => setRow(i, { purpose: e.target.value })} />
              </Field>
            </div>
          ))}

          <button className="btn ghost wide dashed" onClick={() => update({ devices: [...draft.devices, emptyDevice()] })}>
            <Plus size={32} /> {t("dev.add")}
          </button>

          <div className="card grid2 tight">
            <Field required label={t("dev.staff")} error={errors.staffId}>
              <select className="input" value={draft.staffId} onChange={(e) => update({ staffId: e.target.value })}>
                <option value="">{t("dev.choose")}</option>
                {escort_staff.map((s) => <option key={s.id} value={String(s.id)}>{s.name}</option>)}
              </select>
            </Field>
            <Field required label={t("dev.seksi")} error={errors.seksiPkl}>
              <select className="input" value={draft.seksiPkl} onChange={(e) => update({ seksiPkl: e.target.value })}>
                <option value="">{t("dev.choose")}</option>
                {seksi_pkl.map((s) => <option key={s.id} value={String(s.id)}>{s.name}</option>)}
              </select>
            </Field>
          </div>
        </div>
      )}
    </Shell>
  );
}
