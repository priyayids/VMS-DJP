import { useEffect, useRef, useState } from "react";
import { PlugZap, Save } from "lucide-react";
import * as api from "../../api/admin";
import type { BuildingSecret, BuildingSettings, BuildingStep, BuildingValues } from "../../api/admin";
import { errorMessage } from "../../api/errors";
import { useLoad } from "../useLoad";
import { Badge, Button, Card, Field, fmtDateTime, PasswordInput, Table, useToast } from "../ui";

/** Pengguna & Role → Kartu Visitor: the connection to the building-floor VMS (read only) that the kiosk's
 *  "Kartu Visitor" option looks badges up in. When the server's .env sets it, this page only shows it. */
export function BuildingTab() {
  const { data, error, reload } = useLoad(api.buildingSettings);
  if (error) return <p className="a-error block">{error}</p>;
  if (!data) return null;
  return <BuildingForm key={data.updated_at ?? data.source} initial={data} onSaved={reload} />;
}

type Text = Record<keyof BuildingValues, string>;
const MODES: { id: NonNullable<BuildingValues["media_mode"]>; label: string }[] = [
  { id: "http", label: "HTTP: server web mereka menyajikan /media/…" },
  { id: "file", label: "Folder bersama (file share)" },
  { id: "inline", label: "Tersimpan di kolom database (base64)" },
  { id: "sftp", label: "SFTP ke server mereka" },
];
const NUMBERS = new Set<keyof BuildingValues>(["db_port", "sftp_port"]);

function toText(v: BuildingValues): Text {
  return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, x == null ? "" : String(x)])) as Text;
}

function toValues(t: Text): BuildingValues {
  const out: Record<string, string | number | null> = {};
  for (const [k, x] of Object.entries(t)) {
    const v = x.trim();
    out[k] = v === "" ? null : NUMBERS.has(k as keyof BuildingValues) ? Number(v) : v;
  }
  return out as unknown as BuildingValues;
}

function BuildingForm({ initial, onSaved }: { initial: BuildingSettings; onSaved: () => void }) {
  const toast = useToast();
  const locked = initial.source === "env";
  const [f, setF] = useState<Text>(toText(initial.values));
  // null: keep what is stored; "": remove it; text: replace it
  const [secret, setSecret] = useState<Record<BuildingSecret, string | null>>({ db_password: null, sftp_password: null, sftp_key: null });
  const [busy, setBusy] = useState(false);
  const [steps, setSteps] = useState<BuildingStep[] | null>(null);
  const keyInput = useRef<HTMLInputElement>(null);
  const set = (k: keyof BuildingValues, v: string) => setF((x) => ({ ...x, [k]: v }));
  const mode = f.media_mode || "http";

  useEffect(() => setSteps(null), [initial]);

  const save = async () => {
    if (busy) return;
    setBusy(true);
    try {
      await api.saveBuildingSettings({ ...toValues(f), ...secret });
      toast("Pengaturan Kartu Visitor disimpan");
      onSaved();
    } catch (e) {
      toast(errorMessage(e), "err");
    } finally {
      setBusy(false);
    }
  };

  const test = async () => {
    setBusy(true);
    setSteps(null);
    try {
      setSteps(await api.testBuildingSettings());
    } catch (e) {
      toast(errorMessage(e), "err");
    } finally {
      setBusy(false);
    }
  };

  const readKey = (file: File | undefined) => {
    if (!file) return;
    if (file.size > 20_000) return toast("File kunci terlalu besar.", "err");
    file.text().then((t) => setSecret((s) => ({ ...s, sftp_key: t })));
  };

  const secretField = (name: BuildingSecret, label: string, hint: string) => {
    const state = initial.secrets[name];
    const value = secret[name];
    const stored = state === "set" ? "Tersimpan. Kosongkan untuk tetap memakai yang tersimpan."
      : state === "unreadable" ? "Tersimpan tetapi tidak terbaca (VMS_SETTINGS_KEY berubah): isi ulang." : hint;
    return (
      <Field label={label} hint={value === "" ? "Akan dihapus saat disimpan." : stored}>
        <div className="a-row tight">
          {name === "sftp_key" ? (
            <div className="a-upload grow">
              <span className="a-muted">{value ? "File kunci dipilih" : state === "set" ? "Kunci tersimpan" : "Belum ada file"}</span>
              <input ref={keyInput} type="file" hidden onChange={(e) => { readKey(e.target.files?.[0]); e.target.value = ""; }} />
              {!locked && <Button small onClick={() => keyInput.current?.click()}>{state === "set" || value ? "Ganti file" : "Pilih file"}</Button>}
            </div>
          ) : (
            <PasswordInput autoComplete="new-password" disabled={locked} value={value ?? ""}
              placeholder={state === "set" ? "••••••••" : ""}
              onChange={(e) => setSecret((s) => ({ ...s, [name]: e.target.value || null }))} />
          )}
          {state !== "empty" && !locked && (
            <Button small onClick={() => setSecret((s) => ({ ...s, [name]: "" }))}>Hapus</Button>
          )}
        </div>
      </Field>
    );
  };

  const text = (k: keyof BuildingValues, label: string, hint?: string, placeholder?: string) => (
    <Field label={label} hint={hint}>
      <input className="a-input" disabled={locked} value={f[k]} placeholder={placeholder}
        inputMode={NUMBERS.has(k) ? "numeric" : undefined} onChange={(e) => set(k, e.target.value)} />
    </Field>
  );

  return (
    <div className="a-form">
      {locked ? (
        <p className="a-notice" role="status">
          Diatur di file .env server, jadi halaman ini hanya menampilkan. Ubah lewat <b>.\vms.ps1 building-setup</b> di
          server, atau kosongkan VMS_BUILDING_DB_URL di .env agar dapat diatur di sini.
        </p>
      ) : !initial.can_encrypt && (
        <p className="a-notice" role="status">
          VMS_SETTINGS_KEY belum diatur di .env server: kata sandi dan kunci SFTP belum dapat disimpan.
        </p>
      )}

      <Card title="Database VMS gedung">
        <div className="a-grid2">
          {text("db_host", "Host atau IP", "Kosongkan untuk mematikan Kartu Visitor di kiosk.", "mis. 10.0.0.20")}
          {text("db_port", "Port", undefined, "3306")}
          {text("db_name", "Nama database", undefined, "vms_kpdjpnew")}
          {text("db_user", "Pengguna", "Akun khusus baca (SELECT saja) dari vendor gedung.")}
          {secretField("db_password", "Kata sandi", "Belum ada.")}
        </div>
      </Card>

      <Card title="Pencarian kartu">
        <div className="a-grid2">
          {text("badge_prefix", "Awalan nomor kartu", "Hanya tampilan di kiosk. Pengunjung mengetik kode 4 digit, mis. 16 untuk kode 0016.", "VST-")}
          {text("area_code", "Kode area seksi DJP", "visitor_areaID. Kosong = tidak disaring. Tes koneksi menampilkan kode yang ada hari ini.")}
          {text("instansi_code", "Kode instansi DJP", "visitor_instancID. Kosong = tidak disaring.")}
        </div>
      </Card>

      <Card title="Foto KTP dan wajah">
        <div className="a-grid2">
          <Field label="Cara mengambil gambar" hint="Tes koneksi mencoba semua cara yang sudah diisi dan menunjukkan yang berhasil.">
            <select className="a-input" disabled={locked} value={mode} onChange={(e) => set("media_mode", e.target.value)}>
              {MODES.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}
            </select>
          </Field>
          {text("media_url", "URL dasar (HTTP)", "Alamat yang menyajikan path mereka, mis. http://10.0.0.20", "http://")}
          {text("media_dir", "Folder (file share)", "Folder di server VMS yang berisi folder \"media\" mereka. Di produksi: /building-media.")}
          {(mode === "sftp" || f.sftp_user) && (
            <>
            {text("sftp_host", "Host SFTP", "Kosong = host database.")}
            {text("sftp_port", "Port SFTP", undefined, "22")}
            {text("sftp_user", "Pengguna SFTP", "Akun khusus baca.")}
            {secretField("sftp_password", "Kata sandi SFTP", "Atau passphrase kunci, bila memakai kunci.")}
            {secretField("sftp_key", "Kunci privat SFTP", "Opsional. File kunci OpenSSH; tanpa kunci memakai kata sandi.")}
            {text("sftp_dir", "Folder di server mereka", "Yang berisi folder \"media\", mis. /var/www/app", "/")}
            {text("sftp_host_key", "Sidik jari server (pin)", "SHA256:… dari hasil tes koneksi. Kosong = tidak dikunci.")}
            </>
          )}
        </div>
      </Card>

      <div className="a-row tight">
        {!locked && <Button kind="primary" icon={<Save size={16} />} disabled={busy} onClick={save}>Simpan</Button>}
        <Button icon={<PlugZap size={16} />} disabled={busy} onClick={test}>{busy && !steps ? "Menguji…" : "Tes koneksi"}</Button>
        {initial.updated_at && <span className="a-muted small">Terakhir diubah {fmtDateTime(initial.updated_at)}{initial.updated_by ? ` oleh ${initial.updated_by}` : ""}</span>}
      </div>
      {!locked && <p className="a-muted small">Tes koneksi memakai pengaturan yang sudah disimpan.</p>}

      {steps && (
        <Card pad={false} title="Hasil tes koneksi">
          <Table rows={steps.map((s, i) => ({ ...s, id: i }))} id="building-test" pageSize={50}
            columns={[
              { key: "s", header: "Hasil", width: 96, render: (s) => s.passed === null ? <Badge>Info</Badge>
                : <Badge tone={s.passed ? "success" : "danger"}>{s.passed ? "OK" : "Gagal"}</Badge> },
              { key: "w", header: "Pemeriksaan", render: (s) => s.what },
              { key: "d", header: "Keterangan", render: (s) => <span className="a-mono">{s.detail}</span> },
            ]} />
        </Card>
      )}
    </div>
  );
}
