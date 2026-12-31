import { useRef, useState, type FormEvent } from "react";
import { Plus, Send, Trash2 } from "lucide-react";
import * as api from "../../api/admin";
import { errorMessage } from "../../api/errors";
import type { PersonHit } from "../../api/types";
import { cleanByCharset, cleanPhone, MAX } from "../../validation";
import { useLoad } from "../useLoad";
import { AlertDialog, Button, Card, Field, PageHeader, useToast } from "../ui";

const today = () => new Date().toLocaleDateString("sv-SE"); // yyyy-mm-dd, local
const isOther = (s: string) => /^lain/i.test(s.trim());
const lastIfOther = <T extends { name: string }>(xs: T[]) => [...xs].sort((a, b) => Number(isOther(a.name)) - Number(isOther(b.name)));
type Device = { type: string; brand: string; purpose: string };

const blank = () => ({
  id_type_id: 0, id_number: "", name: "", phone: "", email: "", company: "", purpose_id: "", floor_id: "",
  start_date: today(), end_date: today(), details: "", document_number: "", seksi_staff_id: "",
});

/** An image file from the desktop as base64 JPEG, longest side at most `max` px: phone photos are often 5+ MB. */
async function fileToJpeg(f: File, max: number): Promise<string> {
  const img = await createImageBitmap(f);
  const k = Math.min(1, max / Math.max(img.width, img.height));
  const c = document.createElement("canvas");
  c.width = Math.round(img.width * k);
  c.height = Math.round(img.height * k);
  c.getContext("2d")!.drawImage(img, 0, 0, c.width, c.height);
  return c.toDataURL("image/jpeg", 0.88).split(",", 2)[1];
}

function ImagePick({ label, hint, value, onChange }: { label: string; hint: string; value: string; onChange: (b64: string) => void }) {
  const toast = useToast();
  const ref = useRef<HTMLInputElement>(null);
  const pick = async (f?: File) => {
    if (!f) return;
    try { onChange(await fileToJpeg(f, 1600)); } catch { toast("Gambar tidak dapat dibaca.", "err"); }
  };
  return (
    <Field label={label} hint={hint}>
      <div className="a-upload">
        {value ? <img src={`data:image/jpeg;base64,${value}`} alt={label} /> : <span className="a-muted">Belum ada file</span>}
        <input ref={ref} type="file" accept="image/*" hidden onChange={(e) => { pick(e.target.files?.[0]); e.target.value = ""; }} />
        <Button small onClick={() => ref.current?.click()}>{value ? "Ganti file" : "Pilih file"}</Button>
      </div>
    </Field>
  );
}

/** Employee registers their own guest from the desktop: one screen, card and photo from files. Goes to Persetujuan. */
export function Invite() {
  const toast = useToast();
  const { data: opts } = useLoad(async () => {
    const [[purposes, floors, seksi, types, brands], idTypes] = await Promise.all([
      Promise.all((["purposes", "floors", "escort-staff", "device-types", "device-brands"] as const).map(api.masters)),
      api.idTypes(),
    ]);
    return { purposes: lastIfOther(purposes), floors, seksi, types, brands, idTypes };
  });
  const [f, setF] = useState(blank);
  const [card, setCard] = useState("");
  const [face, setFace] = useState("");
  const [devices, setDevices] = useState<Device[] | null>(null);
  const [escort, setEscort] = useState<PersonHit | null>(null);
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<PersonHit[]>([]);
  const [found, setFound] = useState(false);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const set = (k: keyof ReturnType<typeof blank>, v: string | number) => setF((p) => ({ ...p, [k]: v }));
  const typeId = f.id_type_id || opts?.idTypes[0]?.id || 0; // the first type (KTP) until one is picked
  const rule = opts?.idTypes.find((t) => t.id === typeId);

  // Returning guest: a complete ID number fills in what we already know, as on the kiosk.
  const lookup = async (number: string) => {
    if (!rule || number.length < rule.min_length) return; // only a complete number is looked up
    try {
      const r = await api.inviteLookup(rule.id, number);
      if (!r) return setFound(false);
      const lv = r.last_visit;
      setF((p) => ({
        ...p, name: r.name, phone: r.phone ?? "", email: r.email ?? "", company: r.company ?? "",
        purpose_id: lv?.purpose_id ? String(lv.purpose_id) : p.purpose_id, floor_id: lv?.floor_id ? String(lv.floor_id) : p.floor_id,
      }));
      if (r.face_photo && !face) setFace(r.face_photo.split(",", 2)[1]);
      if (r.id_card_photo && !card) setCard(r.id_card_photo.split(",", 2)[1]); // stored card: no upload needed, "Ganti file" replaces it
      setFound(true);
    } catch { /* lookup is a convenience; the form still works */ }
  };
  const search = async (v: string) => {
    setQ(v);
    if (v.replace(/[%_\s]/g, "").length < 3) return setHits([]);
    try { setHits(await api.searchPeople(v)); } catch { setHits([]); }
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!card) return toast("Unggah foto kartu identitas tamu.", "err");
    if (devices && !(escort && f.seksi_staff_id)) return toast("Perangkat perlu pendamping dan Seksi PERKASA.", "err");
    setBusy(true);
    try {
      const r = await api.invite({
        ...f, id_type_id: typeId, purpose_id: Number(f.purpose_id), floor_id: Number(f.floor_id), document_number: f.document_number || null,
        seksi_staff_id: devices ? Number(f.seksi_staff_id) : null, escort_visitor_id: devices ? escort!.id : null,
        devices, id_card: card, face_photo: face || null,
      });
      setDone(r.ticket_code);
      setF(blank()); setCard(""); setFace(""); setDevices(null); setEscort(null); setQ(""); setFound(false);
    } catch (err) {
      toast(errorMessage(err), "err");
    } finally {
      setBusy(false);
    }
  };

  const setDevice = (i: number, k: keyof Device, v: string) => setDevices((ds) => ds!.map((d, j) => (j === i ? { ...d, [k]: v } : d)));

  return (
    <>
      <PageHeader title="Daftarkan Tamu" sub="Daftarkan tamu Anda; Seksi PERKASA tetap menyetujui di Persetujuan." />
      <form className="a-form a-invite" onSubmit={submit}>
        <Card title="Data tamu">
          <div className="a-grid2">
            <Field label="Jenis identitas">
              <select className="a-input" value={typeId} onChange={(e) => {
                const t = opts?.idTypes.find((x) => x.id === Number(e.target.value));
                if (!t) return;
                set("id_type_id", t.id);
                set("id_number", cleanByCharset(t.charset, f.id_number).slice(0, t.max_length));
              }}>
                {opts?.idTypes.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
              </select>
            </Field>
            <Field label="Nomor identitas" hint={found ? "Tamu lama: data terakhir sudah diisi, periksa kembali." : rule?.format}>
              <input className="a-input" required value={f.id_number} maxLength={rule?.max_length}
                onChange={(e) => {
                  if (!rule) return;
                  const v = cleanByCharset(rule.charset, e.target.value).slice(0, rule.max_length);
                  set("id_number", v);
                  lookup(v);
                }} />
            </Field>
            <Field label="Nama lengkap"><input className="a-input" required maxLength={MAX.name} value={f.name} onChange={(e) => set("name", e.target.value)} /></Field>
            <Field label="Instansi / perusahaan"><input className="a-input" required maxLength={MAX.company} value={f.company} onChange={(e) => set("company", e.target.value)} /></Field>
            <Field label="No. HP"><input className="a-input" required inputMode="tel" value={f.phone} onChange={(e) => set("phone", cleanPhone(e.target.value))} /></Field>
            <Field label="Email"><input className="a-input" required type="email" maxLength={MAX.email} value={f.email} onChange={(e) => set("email", e.target.value)} /></Field>
            <ImagePick label="Foto kartu identitas" hint="Wajib. JPG/PNG dari file." value={card} onChange={setCard} />
            <ImagePick label="Foto wajah" hint="Opsional." value={face} onChange={setFace} />
          </div>
        </Card>

        <Card title="Kunjungan">
          <div className="a-grid2">
            <Field label="Keperluan">
              <select className="a-input" required value={f.purpose_id} onChange={(e) => set("purpose_id", e.target.value)}>
                <option value="">Pilih…</option>
                {opts?.purposes.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
            </Field>
            <Field label="Lantai tujuan">
              <select className="a-input" required value={f.floor_id} onChange={(e) => set("floor_id", e.target.value)}>
                <option value="">Pilih…</option>
                {opts?.floors.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
            </Field>
            <Field label="Tanggal mulai"><input className="a-input" type="date" required min={today()} value={f.start_date} onChange={(e) => { set("start_date", e.target.value); if (f.end_date < e.target.value) set("end_date", e.target.value); }} /></Field>
            <Field label="Tanggal selesai"><input className="a-input" type="date" required min={f.start_date} value={f.end_date} onChange={(e) => set("end_date", e.target.value)} /></Field>
            <div className="full"><Field label="Detail keperluan" hint={`${f.details.length}/${MAX.details}`}>
              <textarea className="a-input area" rows={3} required maxLength={MAX.details} value={f.details} onChange={(e) => set("details", e.target.value)} />
            </Field></div>
            <Field label="No. surat / dokumen" hint="Opsional."><input className="a-input" maxLength={MAX.docNumber} value={f.document_number} onChange={(e) => set("document_number", e.target.value)} /></Field>
          </div>
        </Card>

        <Card title="Membawa perangkat" actions={
          <label className="a-check"><input type="checkbox" checked={devices !== null} onChange={(e) => setDevices(e.target.checked ? [{ type: "", brand: "", purpose: "" }] : null)} /> Tamu membawa perangkat</label>}>
          {devices === null ? <p className="a-muted">Centang bila tamu membawa laptop atau perangkat lain ke Data Center.</p> : (
            <div className="a-form">
              <datalist id="inv-types">{opts?.types.map((t) => <option key={t.id} value={t.name} />)}</datalist>
              <datalist id="inv-brands">{opts?.brands.map((t) => <option key={t.id} value={t.name} />)}</datalist>
              {devices.map((d, i) => (
                <div className="a-device-row" key={i}>
                  <input className="a-input" required placeholder="Jenis barang" list="inv-types" maxLength={MAX.deviceType} value={d.type} onChange={(e) => setDevice(i, "type", e.target.value)} />
                  <input className="a-input" required placeholder="Merk / tipe" list="inv-brands" maxLength={MAX.deviceBrand} value={d.brand} onChange={(e) => setDevice(i, "brand", e.target.value)} />
                  <input className="a-input" required placeholder="Keperluan" maxLength={MAX.devicePurpose} value={d.purpose} onChange={(e) => setDevice(i, "purpose", e.target.value)} />
                  <Button icon={<Trash2 size={16} />} aria-label="Hapus perangkat" disabled={devices.length === 1} onClick={() => setDevices(devices.filter((_, j) => j !== i))} />
                </div>
              ))}
              {devices.length < 20 && <div><Button small icon={<Plus size={16} />} onClick={() => setDevices([...devices, { type: "", brand: "", purpose: "" }])}>Tambah perangkat</Button></div>}
              <div className="a-grid2">
                <Field label="Pendamping" hint={escort ? undefined : "Cari nama (min. 3 huruf) atau NIK lengkap dari data pengunjung."}>
                  {escort ? (
                    <div className="a-picked"><span><b>{escort.name}</b> · {escort.id_number_masked}</span><Button small onClick={() => setEscort(null)}>Ganti</Button></div>
                  ) : (
                    <div className="a-suggest">
                      <input className="a-input" value={q} onChange={(e) => search(e.target.value)} placeholder="Cari pendamping…" />
                      {hits.length > 0 && <ul>{hits.map((h) => (
                        <li key={h.id}><button type="button" onClick={() => { setEscort(h); setHits([]); setQ(""); }}><b>{h.name}</b> · {h.id_number_masked}{h.company ? ` · ${h.company}` : ""}</button></li>
                      ))}</ul>}
                    </div>
                  )}
                </Field>
                <Field label="Seksi PERKASA">
                  <select className="a-input" required value={f.seksi_staff_id} onChange={(e) => set("seksi_staff_id", e.target.value)}>
                    <option value="">Pilih…</option>
                    {opts?.seksi.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                  </select>
                </Field>
              </div>
            </div>
          )}
        </Card>

        <div className="a-invite-actions">
          <Button kind="primary" type="submit" icon={<Send size={16} />} disabled={busy}>{busy ? "Mengirim…" : "Daftarkan tamu"}</Button>
        </div>
      </form>
      {done && (
        <AlertDialog kind="success" title="Tamu terdaftar" onClose={() => setDone(null)}>
          Nomor tiket <b>{done}</b>. Kunjungan menunggu persetujuan Seksi PERKASA; tamu cukup menyebutkan nomor tiket di meja tamu.
        </AlertDialog>
      )}
    </>
  );
}
