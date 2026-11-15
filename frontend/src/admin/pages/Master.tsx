import { useState } from "react";
import { Building2, Check, ClipboardList, HardDrive, Pencil, Plus, Tag, Trash2, UserCheck, X } from "lucide-react";
import * as api from "../../api/admin";
import { errorMessage } from "../../api/errors";
import type { MasterItem } from "../../api/types";
import { useLoad } from "../useLoad";
import { TextCell } from "../cells";
import { Badge, Button, Card, Modal, PageHeader, useToast } from "../ui";

const LISTS: { id: api.MasterKind; label: string; icon: typeof Tag; desc: string }[] = [
  { id: "purposes", label: "Keperluan kunjungan", icon: ClipboardList, desc: "Pilihan kartu di layar kiosk." },
  { id: "floors", label: "Lantai", icon: Building2, desc: "Tujuan lantai di kiosk dan laporan." },
  { id: "escort-staff", label: "Seksi PERKASA", icon: UserCheck, desc: "Pilihan Seksi PERKASA di formulir perangkat kiosk, dan pendamping saat check-in." },
  { id: "device-types", label: "Jenis perangkat", icon: HardDrive, desc: "Saran isian formulir Data Center." },
  { id: "device-brands", label: "Merk perangkat", icon: Tag, desc: "Saran isian formulir Data Center." },
];

export function Master() {
  const toast = useToast();
  const [list, setList] = useState<api.MasterKind>("purposes");
  const [edit, setEdit] = useState<MasterItem | null>(null); // id 0 = new item
  const [deleting, setDeleting] = useState<MasterItem | null>(null);
  const [busy, setBusy] = useState(false);
  const meta = LISTS.find((l) => l.id === list)!;
  const { data: items, error, reload } = useLoad(() => api.masters(list), [list]);

  const run = async (fn: () => Promise<unknown>, msg: string) => {
    if (busy) return;
    setBusy(true);
    try {
      await fn();
      toast(msg);
      setEdit(null);
      setDeleting(null);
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
    const body = { name: edit.name.trim(), description: edit.description?.trim() || null, sort_order: edit.sort_order };
    run(() => (edit.id ? api.updateMaster(list, edit.id, body) : api.createMaster(list, body)), "Tersimpan");
  };

  return (
    <>
      <PageHeader title="Master Data" sub="Kelola data referensi kiosk dan laporan." />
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
          actions={<Button kind="navy" small icon={<Plus size={16} />} onClick={() => setEdit({ id: 0, name: "", description: "", sort_order: 0 })}>Tambah</Button>}>
          <p className="a-card-desc">{meta.desc}</p>
          <table className="a-table">
            <thead><tr><th className="a-no">No.</th><th>Nama</th><th>Keterangan</th><th style={{ width: 140 }} /></tr></thead>
            <tbody>
              {edit?.id === 0 && <EditRow no={null} item={edit} onChange={setEdit} onSave={save} onCancel={() => setEdit(null)} />}
              {items?.map((i, n) =>
                edit?.id === i.id ? (
                  <EditRow key={i.id} no={n + 1} item={edit} onChange={setEdit} onSave={save} onCancel={() => setEdit(null)} />
                ) : (
                  <tr key={i.id}>
                    <td className="a-no">{n + 1}</td>
                    <td><TextCell value={i.name} /></td>
                    <td><TextCell value={i.description} /></td>
                    <td style={{ textAlign: "right" }}>
                      <span className="a-row tight end">
                        <Button small icon={<Pencil size={14} />} onClick={() => setEdit(i)}>Ubah</Button>
                        <button type="button" className="a-icon-btn danger" aria-label={`Hapus ${i.name}`} title="Hapus" onClick={() => setDeleting(i)}>
                          <Trash2 size={16} />
                        </button>
                      </span>
                    </td>
                  </tr>
                ),
              )}
            </tbody>
          </table>
          {items?.length === 0 && edit?.id !== 0 && <div className="a-empty-sm"><Badge tone="danger">Daftar kosong — kiosk tidak menampilkan pilihan ini</Badge></div>}
        </Card>
      </div>
      <Modal open={Boolean(deleting)} onClose={() => setDeleting(null)} title={`Hapus ${deleting?.name ?? ""}?`}
        footer={<><Button onClick={() => setDeleting(null)}>Batal</Button>
          <Button kind="danger" disabled={busy} onClick={() => deleting && run(() => api.deleteMaster(list, deleting.id), `${deleting.name} dihapus`)}>Hapus</Button></>}>
        <p>Item tidak lagi muncul di kiosk. Kunjungan dan laporan yang sudah memakainya tetap menampilkan namanya.</p>
      </Modal>
    </>
  );
}

function EditRow({ no, item, onChange, onSave, onCancel }: { no: number | null; item: MasterItem; onChange: (i: MasterItem) => void; onSave: () => void; onCancel: () => void }) {
  const key = (e: React.KeyboardEvent) => { if (e.key === "Enter") onSave(); if (e.key === "Escape") onCancel(); };
  return (
    <tr className="editing">
      <td className="a-no">{no ?? "+"}</td>
      <td><input className="a-input sm" autoFocus placeholder="Nama" value={item.name} onChange={(e) => onChange({ ...item, name: e.target.value })} onKeyDown={key} /></td>
      <td><input className="a-input sm" placeholder="Opsional" value={item.description ?? ""} onChange={(e) => onChange({ ...item, description: e.target.value })} onKeyDown={key} /></td>
      <td style={{ textAlign: "right" }}>
        <span className="a-row tight end">
          <Button small kind="primary" icon={<Check size={14} />} onClick={onSave} aria-label="Simpan" />
          <Button small icon={<X size={14} />} onClick={onCancel} aria-label="Batal" />
        </span>
      </td>
    </tr>
  );
}
