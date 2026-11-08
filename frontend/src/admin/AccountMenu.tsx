import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useNavigate } from "react-router";
import { ChevronUp, ImagePlus, KeyRound, LogOut, Trash2, UserRound } from "lucide-react";
import { changeMyPassword, removeMyPhoto, setMyPhoto } from "../api/admin";
import { tokens } from "../api/client";
import { errorMessage } from "../api/errors";
import type { Me } from "../api/types";
import { personName } from "./format";
import { roleLabel } from "./labels";
import { useBlobUrl } from "./blob";
import { Avatar, Button, Field, Modal, fmtDateTime, fmtTime, useToast } from "./ui";

const isToday = (s: string) => new Date(s).toDateString() === new Date().toDateString();

/** The real photo when there is one; otherwise a neutral person icon, never coloured initials. */
const Photo = ({ url, size }: { url: string | null; size: number }) => (
  <span className="a-account-photo" style={{ width: size, height: size }}>
    {url ? <img src={url} alt="" /> : <UserRound size={size * 0.55} aria-hidden />}
  </span>
);

/** Sidebar account row: opens a menu with profile, password change and logout. */
export function AccountMenu({ user, onUser, onLogout }: { user: Me; onUser: (u: Me) => void; onLogout: () => void }) {
  const [open, setOpen] = useState(false);
  const [dialog, setDialog] = useState<"" | "profile" | "password">("");
  const box = useRef<HTMLDivElement>(null);
  const photo = useBlobUrl(user.photo);
  const navigate = useNavigate();

  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => box.current && !box.current.contains(e.target as Node) && setOpen(false);
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", away);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);

  const pick = (d: "profile" | "password") => {
    setOpen(false);
    setDialog(d);
  };

  return (
    <div className="a-account" ref={box}>
      {open && (
        <div className="a-account-menu" role="menu">
          <div className="a-account-head">
            <Photo url={photo} size={40} />
            <div><b>{personName(user.name)}</b><span>@{user.username}</span></div>
          </div>
          <dl className="a-account-meta">
            <dt>Peran</dt><dd>{roleLabel(user.role_code)}</dd>
            {user.last_login_at && (
              <><dt>Sesi</dt><dd><i className="c-dot success" aria-hidden />Login {isToday(user.last_login_at) ? `hari ini, ${fmtTime(user.last_login_at)}` : fmtDateTime(user.last_login_at)}</dd></>
            )}
          </dl>
          <button role="menuitem" onClick={() => pick("profile")}><UserRound size={16} /> Profil saya</button>
          <button role="menuitem" onClick={() => pick("password")}><KeyRound size={16} /> Ubah kata sandi</button>
          <hr />
          <button role="menuitem" className="danger" onClick={() => { onLogout(); navigate("/admin"); }}>
            <LogOut size={16} /> Keluar
          </button>
        </div>
      )}
      <button className={`a-account-row${open ? " open" : ""}`} aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)}>
        <Photo url={photo} size={32} />
        <span className="a-account-who">
          <b>{personName(user.name)}</b>
          <span>{roleLabel(user.role_code)}</span>
        </span>
        <ChevronUp size={16} className="a-account-chev" />
      </button>
      {/* rendered at page level: the sticky sidebar is its own layer, so a dialog inside it would sit under the page */}
      {createPortal(
        <>
          <ProfileDialog open={dialog === "profile"} user={user} photo={photo} onUser={onUser} onClose={() => setDialog("")} />
          <PasswordDialog open={dialog === "password"} onClose={() => setDialog("")} />
        </>,
        document.body,
      )}
    </div>
  );
}

function ProfileDialog({ open, user, photo, onUser, onClose }: { open: boolean; user: Me; photo: string | null; onUser: (u: Me) => void; onClose: () => void }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const file = useRef<HTMLInputElement>(null);

  const run = async (action: () => Promise<Me>, done: string) => {
    setBusy(true);
    try {
      onUser(await action());
      toast(done);
    } catch (e) {
      toast(errorMessage(e), "err");
    } finally {
      setBusy(false);
    }
  };

  const upload = (f: File | undefined) => {
    if (!f) return;
    const reader = new FileReader();
    reader.onload = () => run(() => setMyPhoto(String(reader.result).split(",", 2)[1]), "Foto profil diperbarui");
    reader.readAsDataURL(f);
  };

  return (
    <Modal open={open} onClose={onClose} title="Profil saya" footer={<Button onClick={onClose}>Tutup</Button>}>
      <div className="a-profile">
        <Avatar name={user.name} photo={photo} size={112} />
        <div className="a-profile-actions">
          <input ref={file} type="file" accept="image/*" hidden onChange={(e) => { upload(e.target.files?.[0]); e.target.value = ""; }} />
          <Button kind="primary" small icon={<ImagePlus size={16} />} disabled={busy} onClick={() => file.current?.click()}>
            {user.photo ? "Ganti foto" : "Unggah foto"}
          </Button>
          {user.photo && (
            <Button small icon={<Trash2 size={16} />} disabled={busy} onClick={() => run(removeMyPhoto, "Foto profil dihapus")}>Hapus</Button>
          )}
          <span className="a-muted">JPG atau PNG, dipotong persegi.</span>
        </div>
      </div>
      <dl className="a-profile-kv">
        <dt>Nama</dt><dd>{user.name}</dd>
        <dt>Username</dt><dd>@{user.username}</dd>
        <dt>Peran</dt><dd>{roleLabel(user.role_code)}</dd>
      </dl>
    </Modal>
  );
}

function PasswordDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const toast = useToast();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const close = () => {
    setCurrent(""); setNext(""); setAgain(""); setError("");
    onClose();
  };
  const save = async () => {
    if (next.length < 10) return setError("Kata sandi baru minimal 10 karakter.");
    if (next !== again) return setError("Ulangi kata sandi baru dengan sama persis.");
    setBusy(true);
    try {
      const remembered = tokens.remembered();
      const { access_token } = await changeMyPassword(current, next, remembered);
      tokens.setStaff(access_token, remembered); // this session continues; every other session is signed out
      toast("Kata sandi diubah. Sesi di perangkat lain telah keluar.");
      close();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open={open} onClose={close} title="Ubah kata sandi"
      footer={<><Button onClick={close}>Batal</Button><Button kind="primary" disabled={busy || !current || !next} onClick={save}>Simpan</Button></>}>
      <div className="a-form">
        <Field label="Kata sandi saat ini">
          <input className="a-input" type="password" autoComplete="current-password" value={current} onChange={(e) => { setCurrent(e.target.value); setError(""); }} />
        </Field>
        <Field label="Kata sandi baru" hint="Minimal 10 karakter.">
          <input className="a-input" type="password" autoComplete="new-password" value={next} onChange={(e) => { setNext(e.target.value); setError(""); }} />
        </Field>
        <Field label="Ulangi kata sandi baru">
          <input className="a-input" type="password" autoComplete="new-password" value={again} onChange={(e) => { setAgain(e.target.value); setError(""); }} />
        </Field>
        {error && <p className="a-error block" role="alert">{error}</p>}
      </div>
    </Modal>
  );
}
