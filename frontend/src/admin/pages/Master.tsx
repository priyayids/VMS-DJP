import { useState } from "react";
import { Building2, Check, ClipboardList, HardDrive, Pencil, Plus, Tag, UserCheck, X } from "lucide-react";
import { actions, uid, useDb, type MasterItem, type Masters } from "../../prototype/store";
import { useAuth } from "../AdminApp";
import { Badge, Button, Card, PageHeader, Toggle, useToast } from "../ui";

const LISTS: { id: keyof Masters; label: string; icon: typeof Tag; hintLabel: string; desc: string }[] = [
  { id: "purposes", label: "Keperluan kunjungan", icon: ClipboardList, hintLabel: "Keterangan", desc: "Pilihan kartu di layar kiosk." },
  { id: "floors", label: "Lantai", icon: Building2, hintLabel: "Keterangan", desc: "Tujuan lantai di kiosk dan laporan." },
  { id: "staff", label: "Staf pendamping", icon: UserCheck, hintLabel: "Username", desc: "Dipilih saat check-in dan formulir perangkat." },
  { id: "deviceTypes", label: "Jenis perangkat", icon: HardDrive, hintLabel: "Keterangan", desc: "Saran isian formulir Data Center." },
  { id: "deviceBrands", label: "Merk perangkat", icon: Tag, hintLabel: "Keterangan", desc: "Saran isian formulir Data Center." },
];

export function Master() {
  const db = useDb();
  const { user } = useAuth();
  const toast = useToast();
  const [list, setList] = useState<keyof Masters>("purposes");
  const [edit, setEdit] = useState<MasterItem | null>(null);
  const meta = LISTS.find((l) => l.id === list)!;
  const items = db.masters[list];

  const save = () => {
    if (!edit) return;
    const label = edit.label.trim();
    if (!label) return toast("Nama wajib diisi", "err");
    if (items.some((i) => i.id !== edit.id && i.label.toLowerCase() === label.toLowerCase())) return toast(`"${label}" sudah ada`, "err");
    actions.saveMaster(list, { ...edit, label, hint: edit.hint?.trim() || undefined }, user.name);
    toast("Tersimpan");
    setEdit(null);
  };

  return (
    <>
      <PageHeader title="Master Data" sub="Data tidak dihapus — nonaktifkan agar tidak muncul di kiosk, riwayat kunjungan tetap utuh." />
      <div className="a-master">
        <nav className="a-master-nav">
          {LISTS.map(({ id, label, icon: Icon }) => (
            <button key={id} className={id === list ? "on" : ""} onClick={() => { setList(id); setEdit(null); }}>
              <Icon size={18} /> {label}
              <span className="count">{db.masters[id].filter((i) => i.active).length}</span>
            </button>
          ))}
        </nav>
        <Card
          title={meta.label}
          actions={<Button kind="navy" small icon={<Plus size={16} />} onClick={() => setEdit({ id: uid(), label: "", hint: "", active: true })}>Tambah</Button>}
          pad={false}
        >
          <p className="a-card-desc">{meta.desc}</p>
          <table className="a-table">
            <thead><tr><th>Nama</th><th>{meta.hintLabel}</th><th style={{ width: 110 }}>Aktif</th><th style={{ width: 120 }} /></tr></thead>
            <tbody>
              {edit && !items.some((i) => i.id === edit.id) && <EditRow item={edit} onChange={setEdit} onSave={save} onCancel={() => setEdit(null)} />}
              {items.map((i) =>
                edit?.id === i.id ? (
                  <EditRow key={i.id} item={edit} onChange={setEdit} onSave={save} onCancel={() => setEdit(null)} />
                ) : (
                  <tr key={i.id} className={i.active ? "" : "inactive"}>
                    <td><b>{i.label}</b></td>
                    <td className="a-muted">{i.hint ?? "–"}</td>
                    <td>
                      <Toggle on={i.active} label={`Aktifkan ${i.label}`} onChange={(v) => { actions.saveMaster(list, { ...i, active: v }, user.name); toast(v ? `${i.label} diaktifkan` : `${i.label} dinonaktifkan`); }} />
                    </td>
                    <td style={{ textAlign: "right" }}>
                      <Button small icon={<Pencil size={14} />} onClick={() => setEdit(i)}>Ubah</Button>
                    </td>
                  </tr>
                ),
              )}
            </tbody>
          </table>
          {items.every((i) => !i.active) && <div className="a-empty-sm"><Badge tone="red">Tidak ada item aktif — kiosk tidak menampilkan pilihan ini</Badge></div>}
        </Card>
      </div>
    </>
  );
}

function EditRow({ item, onChange, onSave, onCancel }: { item: MasterItem; onChange: (i: MasterItem) => void; onSave: () => void; onCancel: () => void }) {
  const key = (e: React.KeyboardEvent) => { if (e.key === "Enter") onSave(); if (e.key === "Escape") onCancel(); };
  return (
    <tr className="editing">
      <td><input className="a-input sm" autoFocus placeholder="Nama" value={item.label} onChange={(e) => onChange({ ...item, label: e.target.value })} onKeyDown={key} /></td>
      <td><input className="a-input sm" placeholder="Opsional" value={item.hint ?? ""} onChange={(e) => onChange({ ...item, hint: e.target.value })} onKeyDown={key} /></td>
      <td><Toggle on={item.active} label="Aktif" onChange={(v) => onChange({ ...item, active: v })} /></td>
      <td style={{ textAlign: "right" }}>
        <span className="a-row tight end">
          <Button small kind="primary" icon={<Check size={14} />} onClick={onSave} aria-label="Simpan" />
          <Button small icon={<X size={14} />} onClick={onCancel} aria-label="Batal" />
        </span>
      </td>
    </tr>
  );
}
