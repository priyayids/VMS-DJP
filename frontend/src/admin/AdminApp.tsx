import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { Navigate, NavLink, Route, Routes, useLocation } from "react-router";
import {
  BookOpenCheck, ClipboardCheck, UserPlus, Database, FileSpreadsheet, LayoutDashboard, ScrollText, Users, UserSquare2,
} from "lucide-react";
import "./admin.css";
import { isDown, onServerDown, onUnauthorized, tokens } from "../api/client";
import { me as fetchMe } from "../api/admin";
import type { Me } from "../api/types";
import { ToastProvider } from "./ui";
import { AccountMenu } from "./AccountMenu";
import { ServerDown } from "./ServerDown";
import { Login } from "./pages/Login";
import { Dashboard } from "./pages/Dashboard";
import { Requests } from "./pages/Requests";
import { Visits } from "./pages/Visits";
import { Visitors } from "./pages/Visitors";
import { Report } from "./pages/Report";
import { UsersPage } from "./pages/Users";
import { Master } from "./pages/Master";
import { Log } from "./pages/Log";
import { Invite } from "./pages/Invite";

// The menu follows permissions, not role names: roles are editable data; the server enforces every action anyway.
type Can = (perm: string) => boolean;
interface NavItem { path: string; label: string; icon: typeof LayoutDashboard; show: (can: Can) => boolean; element: ReactNode }
const NAV: NavItem[] = [
  { path: "dashboard", label: "Dashboard", icon: LayoutDashboard, show: () => true, element: <Dashboard /> },
  { path: "invite", label: "Daftarkan Tamu", icon: UserPlus, show: (c) => c("visit.invite"), element: <Invite /> },
  { path: "requests", label: "Persetujuan", icon: ClipboardCheck, show: (c) => c("visit.approve"), element: <Requests /> },
  { path: "visits", label: "Kunjungan Hari Ini", icon: BookOpenCheck, show: (c) => c("visit.checkin") || c("visit.checkout"), element: <Visits /> },
  { path: "visitors", label: "Pengunjung", icon: UserSquare2, show: (c) => c("visit.approve") || c("visitor.edit") || c("visitor.view_id"), element: <Visitors /> },
  { path: "report", label: "Laporan", icon: FileSpreadsheet, show: (c) => c("report.export"), element: <Report /> },
  { path: "log", label: "Log Aktivitas", icon: ScrollText, show: (c) => c("audit.view"), element: <Log /> },
  { path: "users", label: "Pengguna & Role", icon: Users, show: (c) => c("user.manage") || c("role.manage"), element: <UsersPage /> },
  { path: "master", label: "Master Data", icon: Database, show: (c) => c("master.manage"), element: <Master /> },
];

// Desk-only roles land on today's visits; everyone else on the dashboard.
export const homeFor = (me: Me) => {
  const has = (p: string) => me.permissions.includes(p);
  if (has("visit.checkin") && !has("visit.approve")) return "/admin/visits";
  if (has("visit.invite") && !has("visit.approve") && !has("visit.checkin")) return "/admin/invite"; // employee role
  return "/admin/dashboard";
};

/** Token expiry in ms since epoch, from the JWT's `exp` claim; Infinity when unreadable. */
export function tokenExpiry(token: string | null): number {
  try {
    const exp = JSON.parse(atob(token!.split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))).exp;
    return typeof exp === "number" ? exp * 1000 : Infinity;
  } catch {
    return Infinity;
  }
}

const AuthCtx = createContext<{ user: Me; can: Can; logout: () => void; setUser: (u: Me) => void }>(null!);
export const useAuth = () => useContext(AuthCtx);

export default function AdminApp() {
  const [user, setUser] = useState<Me | null>(null);
  const [checking, setChecking] = useState(() => Boolean(tokens.staff()));

  const [notice, setNotice] = useState("");
  const [down, setDown] = useState(false);

  const logout = useCallback(() => {
    tokens.setStaff(null);
    setUser(null);
  }, []);

  // Session ended without the user asking: back to the login page with a notice.
  const expire = useCallback(() => {
    if (tokens.staff()) setNotice("Sesi Anda telah berakhir. Silakan masuk kembali.");
    logout();
  }, [logout]);

  // Any 401 (expired or revoked session, deactivated account) ends the session cleanly.
  // An unreachable server is not a logout: keep the session and show the server-down page until it answers.
  useEffect(() => {
    onUnauthorized(expire);
    onServerDown(() => setDown(true));
    return () => {
      onUnauthorized(null);
      onServerDown(null);
    };
  }, [expire]);

  // Log out when the token expires, even if the page sits idle. A short poll (not one long timer) survives sleep
  // and picks up the new token a password change issues.
  useEffect(() => {
    if (!user) return;
    const check = () => tokenExpiry(tokens.staff()) <= Date.now() && expire();
    const t = setInterval(check, 30_000);
    document.addEventListener("visibilitychange", check);
    return () => {
      clearInterval(t);
      document.removeEventListener("visibilitychange", check);
    };
  }, [user, expire]);

  const boot = useCallback(() => {
    if (!tokens.staff()) return;
    fetchMe()
      .then(setUser)
      .catch((e) => (isDown(e) ? setDown(true) : expire()))
      .finally(() => setChecking(false));
  }, [expire]);
  useEffect(boot, [boot]);

  const back = useCallback(() => {
    setDown(false);
    if (!user) boot();
  }, [user, boot]);

  if (checking) return null;
  if (down && !user) return <ServerDown onBack={back} />;
  const can: Can = (perm) => Boolean(user?.permissions.includes(perm));

  return (
    <ToastProvider>
      {user ? (
        <AuthCtx.Provider value={{ user, can, logout, setUser }}>
          <Shell />
          {down && <ServerDown overlay onBack={back} />}
        </AuthCtx.Provider>
      ) : (
        <Routes>
          <Route path="*" element={<Login notice={notice} onLogin={(u) => { setNotice(""); setUser(u); }} />} />
        </Routes>
      )}
    </ToastProvider>
  );
}

function Shell() {
  const { user, can, logout, setUser } = useAuth();
  const nav = NAV.filter((n) => n.show(can));
  const loc = useLocation();

  return (
    <div className="a-shell">
      <aside className="a-side">
        <img src="/logo-djp.png" alt="Kementerian Keuangan · Direktorat Jenderal Pajak" className="a-logo" />
        <p className="a-app-name">Visitor Management System</p>
        <nav>
          {nav.map(({ path, label, icon: Icon }) => (
            <NavLink key={path} to={`/admin/${path}`} className={({ isActive }) => (isActive ? "on" : "")}>
              <Icon size={20} strokeWidth={1.9} />
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="a-side-foot">
          <AccountMenu user={user} onUser={setUser} onLogout={logout} />
        </div>
      </aside>
      <main className="a-main" key={loc.pathname}>
        <Routes>
          {nav.map((n) => <Route key={n.path} path={n.path} element={n.element} />)}
          <Route path="*" element={<Navigate to={homeFor(user)} replace />} />
        </Routes>
      </main>
    </div>
  );
}
