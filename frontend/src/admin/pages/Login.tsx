import { useState } from "react";
import { useNavigate } from "react-router";
import { Eye, EyeOff, LogIn } from "lucide-react";
import { useDb, type User } from "../../prototype/store";
import { Button, Field } from "../ui";
import { homeFor, ROLE_LABEL } from "../AdminApp";

// PROTOTYPE: every demo account uses this password; real auth is server-side (bcrypt + session) in the backend phase.
const DEMO_PASSWORD = "demo123";

export function Login({ onLogin }: { onLogin: (u: User) => void }) {
  const db = useDb();
  const navigate = useNavigate();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [error, setError] = useState("");

  const enter = (u: User) => {
    onLogin(u);
    navigate(homeFor(u.role), { replace: true });
  };

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const u = db.users.find((x) => x.username === username.trim());
    // One generic message: don't reveal whether the username exists.
    if (!u || !u.active || password !== DEMO_PASSWORD) return setError("Username atau kata sandi salah.");
    enter(u);
  };

  const demo = db.users.filter((u, i, all) => u.active && all.findIndex((x) => x.role === u.role) === i);

  return (
    <div className="a-login">
      <div className="a-login-art" aria-hidden="true">
        <svg viewBox="0 0 600 800" preserveAspectRatio="none">
          <path d="M-20 520 C 120 420, 260 640, 420 520 S 560 440, 640 520" />
          <path d="M-20 640 C 140 560, 280 760, 440 640 S 580 580, 640 660" />
        </svg>
        <div>
          <p>Direktorat Jenderal Pajak</p>
          <h2>Buku Tamu Digital</h2>
          <span>Persetujuan kunjungan, check-in petugas keamanan, dan laporan dalam satu tempat.</span>
        </div>
      </div>
      <div className="a-login-panel">
        <form className="a-login-card" onSubmit={submit}>
          <img src="/logo-djp.png" alt="Kementerian Keuangan · Direktorat Jenderal Pajak" />
          <h1>Masuk</h1>
          <p className="a-muted">Gunakan akun petugas Anda.</p>
          <Field label="Username">
            <input className="a-input" value={username} autoFocus autoComplete="username" onChange={(e) => { setUsername(e.target.value); setError(""); }} />
          </Field>
          <Field label="Kata sandi">
            <div className="a-input-wrap">
              <input className="a-input" type={show ? "text" : "password"} value={password} autoComplete="current-password" onChange={(e) => { setPassword(e.target.value); setError(""); }} />
              <button type="button" className="a-icon-btn" aria-label={show ? "Sembunyikan" : "Tampilkan"} onClick={() => setShow(!show)}>
                {show ? <EyeOff size={18} /> : <Eye size={18} />}
              </button>
            </div>
          </Field>
          {error && <p className="a-error block" role="alert">{error}</p>}
          <Button kind="primary" type="submit" icon={<LogIn size={18} />}>Masuk</Button>

          <div className="a-demo">
            <p>Prototipe: masuk cepat sebagai</p>
            <div className="a-row wrap">
              {demo.map((u) => (
                <button type="button" key={u.id} className="a-chip" onClick={() => enter(u)}>
                  {ROLE_LABEL[u.role]}
                </button>
              ))}
            </div>
            <span className="a-hint">atau username mis. <code>admin</code>, kata sandi <code>{DEMO_PASSWORD}</code></span>
          </div>
        </form>
      </div>
    </div>
  );
}
