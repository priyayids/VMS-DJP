import { useState } from "react";
import { Copy, KeyRound, Monitor, Pencil, Trash2 } from "lucide-react";
import * as api from "../../api/admin";
import type { ApiKey, KioskDevice } from "../../api/admin";
import { errorMessage } from "../../api/errors";
import { useLoad } from "../useLoad";
import { EntityCell, TextCell } from "../cells";
import { Button, Card, Field, fmtAgo, fmtDateTime, Modal, Table, useToast } from "../ui";

/** Pengguna & Role → Access Keys: kiosk tokens, and API keys of other systems (building-floor VMS). Deleting one
 *  removes its access at once; the activity log and past visits keep its name. */
export function ApiKeysTab() {
  return (
    <>
      <KioskTokensCard />
      <ApiKeysCard />
    </>
  );
}

type Secret = { name: string; secret: string };
const lastUsed = (s: string | null) => (s ? fmtAgo(s) : "Belum pernah");

/** Pencil (the row opens the form) and a delete button that does not open the row. */
function RowActions({ label, onDelete }: { label: string; onDelete: () => void }) {
  return (
    <span className="a-row tight end">
      <Pencil size={16} className="a-row-ico" aria-hidden />
      <button type="button" className="a-icon-btn danger" aria-label={`Hapus ${label}`} title="Hapus"
        onClick={(e) => { e.stopPropagation(); onDelete(); }}>
        <Trash2 size={16} />
      </button>
    </span>
  );
}

function useSave(onSaved: () => void, onClose: () => void) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const run = async (fn: () => Promise<unknown>, msg?: string) => {
    if (busy) return;
    setBusy(true);
    try {
      await fn();
      if (msg) toast(msg);
      onSaved();
      onClose();
    } catch (e) {
      toast(errorMessage(e), "err");
      setBusy(false);
    }
  };
  return { busy, run };
}

function ConfirmDelete({ what, name, remove, onDone, onClose }: {
  what: string; name: string; remove: () => Promise<unknown>; onDone: () => void; onClose: () => void;
}) {
  const { busy, run } = useSave(onDone, onClose);
  return (
    <Modal open onClose={onClose} title={`Hapus ${what} ${name}?`}
      footer={<><Button onClick={onClose}>Batal</Button>
        <Button kind="danger" disabled={busy} onClick={() => run(remove, `${what[0].toUpperCase()}${what.slice(1)} ${name} dihapus`)}>Hapus</Button></>}>
      <p>Akses langsung dicabut dan tidak dapat dipulihkan. Riwayat kunjungan dan log aktivitas tetap tersimpan.</p>
    </Modal>
  );
}

function KioskTokensCard() {
  const { data, error, reload } = useLoad(api.kioskDevices);
  const [editing, setEditing] = useState<KioskDevice | "new" | null>(null);
  const [deleting, setDeleting] = useState<KioskDevice | null>(null);
  const [created, setCreated] = useState<Secret | null>(null);
  return (
    <>
      {error && <p className="a-error block">{error}</p>}
      <Card pad={false} title="Kiosk Tokens"
        actions={<Button small kind="navy" icon={<Monitor size={16} />} onClick={() => setEditing("new")}>New kiosk token</Button>}>
        <Table
          rows={data ?? []}
          id="kiosk-devices"
          onRowClick={setEditing}
          empty="Belum ada kiosk token."
          columns={[
            { key: "n", header: "Kiosk", render: (d) => <EntityCell name={d.name} sub={`Dibuat ${fmtDateTime(d.created_at)}`} /> },
            { key: "seen", header: "Terakhir aktif", render: (d) => <TextCell value={lastUsed(d.last_seen_at)} /> },
            { key: "e", header: "", width: 96, align: "right", render: (d) => <RowActions label={`kiosk token ${d.name}`} onDelete={() => setDeleting(d)} /> },
          ]}
        />
      </Card>
      {editing && <KioskForm key={editing === "new" ? "new" : editing.id} initial={editing === "new" ? null : editing}
        onClose={() => setEditing(null)} onSaved={reload} onCreated={setCreated} />}
      {deleting && <ConfirmDelete what="kiosk token" name={deleting.name} onDone={reload} onClose={() => setDeleting(null)}
        remove={() => api.deleteKioskDevice(deleting.id)} />}
      {created && <ShowOnce {...created} kiosk onClose={() => setCreated(null)} />}
    </>
  );
}

function KioskForm({ initial, onClose, onSaved, onCreated }: {
  initial: KioskDevice | null; onClose: () => void; onSaved: () => void; onCreated: (k: Secret) => void;
}) {
  const [name, setName] = useState(initial?.name ?? "");
  const { busy, run } = useSave(onSaved, onClose);
  const save = () => run(async () => {
    if (initial) return void (await api.updateKioskDevice(initial.id, { name: name.trim() }));
    const d = await api.createKioskDevice(name.trim());
    onCreated({ name: d.name, secret: d.token });
  }, initial ? "Perubahan disimpan" : undefined);
  return (
    <Modal open medium onClose={onClose} title={initial ? initial.name : "New kiosk token"}
      sub={initial ? `Terakhir aktif: ${initial.last_seen_at ? fmtDateTime(initial.last_seen_at) : "belum pernah"}` : "Satu token untuk satu PC kiosk"}
      footer={<><Button onClick={onClose}>Batal</Button><Button kind="primary" disabled={busy || name.trim().length < 3} onClick={save}>Simpan</Button></>}>
      <Field label="Nama kiosk" hint="Mis. Kiosk Lobby Lantai 1. Tampil di log aktivitas.">
        <input className="a-input" maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
      </Field>
    </Modal>
  );
}

function ApiKeysCard() {
  const { data, error, reload } = useLoad(api.apiKeys);
  const [editing, setEditing] = useState<ApiKey | "new" | null>(null);
  const [deleting, setDeleting] = useState<ApiKey | null>(null);
  const [created, setCreated] = useState<Secret | null>(null);
  return (
    <>
      {error && <p className="a-error block">{error}</p>}
      <Card pad={false} title="API Keys"
        actions={<Button small kind="navy" icon={<KeyRound size={16} />} onClick={() => setEditing("new")}>New API key</Button>}>
        <Table
          rows={data ?? []}
          id="api-keys"
          onRowClick={setEditing}
          empty="Belum ada API key."
          columns={[
            { key: "n", header: "Sistem", render: (k) => <EntityCell name={k.name} sub={`Dibuat ${fmtDateTime(k.created_at)}`} /> },
            { key: "ip", header: "Alamat IP diizinkan", render: (k) => <TextCell value={k.allowed_ips ?? "Semua alamat"} /> },
            { key: "seen", header: "Terakhir dipakai", render: (k) => <TextCell value={lastUsed(k.last_seen_at)} /> },
            { key: "e", header: "", width: 96, align: "right", render: (k) => <RowActions label={`API key ${k.name}`} onDelete={() => setDeleting(k)} /> },
          ]}
        />
      </Card>
      {editing && <ApiKeyForm key={editing === "new" ? "new" : editing.id} initial={editing === "new" ? null : editing}
        onClose={() => setEditing(null)} onSaved={reload} onCreated={setCreated} />}
      {deleting && <ConfirmDelete what="API key" name={deleting.name} onDone={reload} onClose={() => setDeleting(null)}
        remove={() => api.deleteApiKey(deleting.id)} />}
      {created && <ShowOnce {...created} onClose={() => setCreated(null)} />}
    </>
  );
}

function ApiKeyForm({ initial, onClose, onSaved, onCreated }: {
  initial: ApiKey | null; onClose: () => void; onSaved: () => void; onCreated: (k: Secret) => void;
}) {
  const [name, setName] = useState(initial?.name ?? "");
  const [ips, setIps] = useState(initial?.allowed_ips ?? "");
  const { busy, run } = useSave(onSaved, onClose);
  const save = () => run(async () => {
    const body = { name: name.trim(), allowed_ips: ips.trim() || null };
    if (initial) return void (await api.updateApiKey(initial.id, body));
    const k = await api.createApiKey(body);
    onCreated({ name: k.name, secret: k.key });
  }, initial ? "Perubahan disimpan" : undefined);
  return (
    <Modal open medium onClose={onClose} title={initial ? initial.name : "New API key"}
      sub={initial ? `Terakhir dipakai: ${initial.last_seen_at ? fmtDateTime(initial.last_seen_at) : "belum pernah"}` : "Untuk sistem lain, mis. VMS gedung"}
      footer={<><Button onClick={onClose}>Batal</Button><Button kind="primary" disabled={busy || name.trim().length < 3} onClick={save}>Simpan</Button></>}>
      <div className="a-form">
        <Field label="Nama sistem" hint="Mis. VMS Gedung Lantai 5. Tampil di Persetujuan dan log aktivitas.">
          <input className="a-input" maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <Field label="Alamat IP diizinkan" hint="Opsional. IP atau rentang server sistem tersebut, pisahkan dengan koma (mis. 10.5.0.10, 10.6.0.0/24). Kosong = semua alamat.">
          <input className="a-input" maxLength={500} value={ips} onChange={(e) => setIps(e.target.value)} placeholder="Semua alamat" />
        </Field>
      </div>
    </Modal>
  );
}

function ShowOnce({ name, secret: value, kiosk, onClose }: Secret & { kiosk?: boolean; onClose: () => void }) {
  const toast = useToast();
  const copy = (text: string, what: string) => navigator.clipboard.writeText(text).then(() => toast(`${what} disalin`));
  const link = `${window.location.origin}/?kiosk_token=${encodeURIComponent(value)}`;
  return (
    <Modal open onClose={onClose} title={kiosk ? `Kiosk token untuk ${name}` : `API key untuk ${name}`}
      footer={<Button kind="primary" onClick={onClose}>Sudah saya simpan</Button>}>
      {kiosk ? (
        <p>Masukkan token ini saat menjalankan installer kiosk, atau buka tautan di bawah sekali di browser PC kiosk. Token <b>hanya ditampilkan sekali</b>; bila hilang, buat token baru dan hapus yang lama.</p>
      ) : (
        <p>Salin dan berikan API key ini ke pengelola sistem tersebut. Key <b>hanya ditampilkan sekali</b>; bila hilang, buat key baru dan hapus yang lama.</p>
      )}
      <div className="a-secret">
        <code>{value}</code>
        <Button small icon={<Copy size={16} />} onClick={() => copy(value, kiosk ? "Token" : "API key")}>Salin</Button>
      </div>
      {kiosk && (
        <div className="a-secret">
          <code>{link}</code>
          <Button small icon={<Copy size={16} />} onClick={() => copy(link, "Tautan")}>Salin tautan</Button>
        </div>
      )}
    </Modal>
  );
}
