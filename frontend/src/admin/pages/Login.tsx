import { useState } from "react";
import { useNavigate } from "react-router";
import { Eye, EyeOff, LogIn } from "lucide-react";
import { Button, Field } from "../ui";
import { homeFor } from "../AdminApp";
import { login } from "../../api/admin";
import { tokens } from "../../api/client";
import { errorMessage } from "../../api/errors";
import type { Me } from "../../api/types";

export function Login({ onLogin }: { onLogin: (u: Me) => void }) {
  const navigate = useNavigate();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [remember, setRemember] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    try {
      const r = await login(username.trim(), password, remember);
      tokens.setStaff(r.access_token, remember);
      onLogin(r.user);
      navigate(homeFor(r.user), { replace: true });
    } catch (err) {
      setError(errorMessage(err)); // one message for unknown user and wrong password (server does the same)
      setBusy(false);
    }
  };

  return (
    <div className="a-login">
      <div className="a-login-art" aria-hidden="true">
        <svg viewBox="0 0 600 800" preserveAspectRatio="none">
          <path d="M-20 520 C 120 420, 260 640, 420 520 S 560 440, 640 520" />
          <path d="M-20 640 C 140 560, 280 760, 440 640 S 580 580, 640 660" />
        </svg>
        <div>
          <p>Direktorat Jenderal Pajak</p>
          <h2>Visitor Management System</h2>
        </div>
      </div>
      <div className="a-login-panel">
        <form className="a-login-card" onSubmit={submit}>
          <img src="/logo-djp.png" alt="Kementerian Keuangan · Direktorat Jenderal Pajak" />
          <h1>Masuk</h1>
          <p className="a-muted">Gunakan akun petugas Anda.</p>
          <Field label="Username">
            <input className="a-input" name="username" value={username} autoFocus autoComplete="username"
              onChange={(e) => { setUsername(e.target.value); setError(""); }} />
          </Field>
          <Field label="Kata sandi">
            <div className="a-input-wrap">
              <input className="a-input" name="password" type={show ? "text" : "password"} value={password} autoComplete="current-password"
                onChange={(e) => { setPassword(e.target.value); setError(""); }} />
              <button type="button" className="a-icon-btn" aria-label={show ? "Sembunyikan" : "Tampilkan"} onClick={() => setShow(!show)}>
                {show ? <EyeOff size={18} /> : <Eye size={18} />}
              </button>
            </div>
          </Field>
          <label className="a-remember">
            <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
            Ingat saya
          </label>
          {error && <p className="a-error block" role="alert">{error}</p>}
          <Button kind="primary" type="submit" disabled={busy} icon={<LogIn size={18} />}>{busy ? "Memeriksa…" : "Masuk"}</Button>
        </form>
      </div>
    </div>
  );
}
