import { useState } from "react";
import { Building2, Check, ClipboardList, HardDrive, Pencil, Plus, Tag, UserCheck, X } from "lucide-react";
import * as api from "../../api/admin";
import { errorMessage } from "../../api/errors";
import type { MasterItem } from "../../api/types";
import { useLoad } from "../useLoad";
import { TextCell } from "../cells";
import { Badge, Button, Card, PageHeader, Toggle, useToast } from "../ui";

const LISTS: { id: api.MasterKind; label: string; icon: typeof Tag; desc: string }[] = [
  { id: "purposes", label: "Keperluan kunjungan", icon: ClipboardList, desc: "Pilihan kartu di layar kiosk." },
  { id: "floors", label: "Lantai", icon: Building2, desc: "Tujuan lantai di kiosk dan laporan." },
  { id: "escort-staff", label: "Staf pendamping", icon: UserCheck, desc: "Dipilih saat check-in dan formulir perangkat." },
  { id: "device-types", label: "Jenis perangkat", icon: HardDrive, desc: "Saran isian formulir Data Center." },
  { id: "device-brands", label: "Merk perangkat", icon: Tag, desc: "Saran isian formulir Data Center." },
];

export function Master() {
  const toast = useToast();
  const [list, setList] = useState<api.MasterKind>("purposes");
  const [edit, setEdit] = useState<MasterItem | null>(null); // id 0 = new item
  const [busy, setBusy] = useState(false);
  const meta = LISTS.find((l) => l.id === list)!;
  const { data: items, error, reload } = useLoad(() => api.masters(list, true), [list]);

  const persist = async (item: MasterItem, msg: string) => {
    if (busy) return;
    setBusy(true);
    try {
      const body = { name: item.name.trim(), description: item.description?.trim() || null, sort_order: item.sort_order };
      await (item.id ? api.updateMaster(list, item.id, { ...body, active: item.active }) : api.createMaster(list, body));
      toast(msg);
      setEdit(null);
      reload();
    } catch (e) {
      toast(errorMessage(e), "err");
    } finally {
      setBusy(false);
    }
  };
  const save = () => {
    if (!edit) return;
    if (!edit.name.trim()) return toast("Nama wajib diisi", "err");
    if (items?.some((i) => i.id !== edit.id && i.name.toLowerCase() === edit.name.trim().toLowerCase())) return toast(`"${edit.name.trim()}" sudah ada`, "err");
    persist(edit, "Tersimpan");
  };

  return (
    <>
      <PageHeader title="Master Data" sub="Data tidak dihapus — nonaktifkan agar tidak muncul di kiosk, riwayat kunjungan tetap utuh." />
      {error && <p className="a-error block">{error}</p>}
      <div className="a-master">
        <nav className="a-master-nav">
          {LISTS.map(({ id, label, icon: Icon }) => (
            <button key={id} className={id === list ? "on" : ""} onClick={() => { setList(id); setEdit(null); }}>
              <Icon size={18} /> {label}
            </button>
          ))}
        </nav>
        <Card title={meta.label} pad={false}
          actions={<Button kind="navy" small icon={<Plus size={16} />} onClick={() => setEdit({ id: 0, name: "", description: "", active: true, sort_order: 0 })}>Tambah</Button>}>
          <p className="a-card-desc">{meta.desc}</p>
          <table className="a-table">
            <thead><tr><th>Nama</th><th>Keterangan</th><th style={{ width: 110 }}>Aktif</th><th style={{ width: 120 }} /></tr></thead>
            <tbody>
              {edit?.id === 0 && <EditRow item={edit} onChange={setEdit} onSave={save} onCancel={() => setEdit(null)} />}
              {items?.map((i) =>
                edit?.id === i.id ? (
                  <EditRow key={i.id} item={edit} onChange={setEdit} onSave={save} onCancel={() => setEdit(null)} />
                ) : (
                  <tr key={i.id} className={i.active ? "" : "inactive"}>
                    <td><TextCell value={i.name} /></td>
                    <td><TextCell value={i.description} /></td>
                    <td><Toggle on={i.active} label={`Aktifkan ${i.name}`} onChange={(v) => persist({ ...i, active: v }, v ? `${i.name} diaktifkan` : `${i.name} dinonaktifkan`)} /></td>
                    <td style={{ textAlign: "right" }}><Button small icon={<Pencil size={14} />} onClick={() => setEdit(i)}>Ubah</Button></td>
                  </tr>
                ),
              )}
            </tbody>
          </table>
          {items && items.every((i) => !i.active) && <div className="a-empty-sm"><Badge tone="danger">Tidak ada item aktif — kiosk tidak menampilkan pilihan ini</Badge></div>}
        </Card>
      </div>
    </>
  );
}

function EditRow({ item, onChange, onSave, onCancel }: { item: MasterItem; onChange: (i: MasterItem) => void; onSave: () => void; onCancel: () => void }) {
  const key = (e: React.KeyboardEvent) => { if (e.key === "Enter") onSave(); if (e.key === "Escape") onCancel(); };
  return (
    <tr className="editing">
      <td><input className="a-input sm" autoFocus placeholder="Nama" value={item.name} onChange={(e) => onChange({ ...item, name: e.target.value })} onKeyDown={key} /></td>
      <td><input className="a-input sm" placeholder="Opsional" value={item.description ?? ""} onChange={(e) => onChange({ ...item, description: e.target.value })} onKeyDown={key} /></td>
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
