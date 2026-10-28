import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { Navigate, NavLink, Route, Routes, useLocation, useNavigate } from "react-router";
import {
  BookOpenCheck, ClipboardCheck, Database, FileSpreadsheet, LayoutDashboard, LogOut, ScrollText, ShieldCheck, Users, UserSquare2,
} from "lucide-react";
import "./admin.css";
import { onUnauthorized, tokens } from "../api/client";
import { me as fetchMe, version as fetchVersion } from "../api/admin";
import type { Me } from "../api/types";
import { Avatar, Badge, ToastProvider } from "./ui";
import { Login } from "./pages/Login";
import { Dashboard } from "./pages/Dashboard";
import { Requests } from "./pages/Requests";
import { Visits } from "./pages/Visits";
import { Visitors } from "./pages/Visitors";
import { Report } from "./pages/Report";
import { UsersPage } from "./pages/Users";
import { Master } from "./pages/Master";
import { Log } from "./pages/Log";

export const ROLE_LABEL: Record<string, string> = { SUPER_ADMIN: "Super Administrator", SEKSI_PKL: "Seksi PKL", SECURITY: "Security" };

// The menu follows permissions, not role names: roles are editable data; the server enforces every action anyway.
type Can = (perm: string) => boolean;
interface NavItem { path: string; label: string; icon: typeof LayoutDashboard; show: (can: Can) => boolean; element: ReactNode }
const NAV: NavItem[] = [
  { path: "dashboard", label: "Dashboard", icon: LayoutDashboard, show: () => true, element: <Dashboard /> },
  { path: "requests", label: "Persetujuan", icon: ClipboardCheck, show: (c) => c("visit.approve"), element: <Requests /> },
  { path: "visits", label: "Kunjungan Hari Ini", icon: BookOpenCheck, show: (c) => c("visit.checkin") || c("visit.checkout"), element: <Visits /> },
  { path: "visitors", label: "Pengunjung", icon: UserSquare2, show: (c) => c("visit.approve") || c("visitor.edit") || c("visitor.view_id"), element: <Visitors /> },
  { path: "report", label: "Laporan", icon: FileSpreadsheet, show: (c) => c("report.export"), element: <Report /> },
  { path: "log", label: "Log Aktivitas", icon: ScrollText, show: (c) => c("audit.view"), element: <Log /> },
  { path: "users", label: "Pengguna & Role", icon: Users, show: (c) => c("user.manage") || c("role.manage"), element: <UsersPage /> },
  { path: "master", label: "Master Data", icon: Database, show: (c) => c("master.manage"), element: <Master /> },
];

// Desk-only roles land on today's visits; everyone else on the dashboard.
export const homeFor = (me: Me) =>
  me.permissions.includes("visit.checkin") && !me.permissions.includes("visit.approve") ? "/admin/visits" : "/admin/dashboard";

const AuthCtx = createContext<{ user: Me; can: Can; logout: () => void }>(null!);
export const useAuth = () => useContext(AuthCtx);

export default function AdminApp() {
  const [user, setUser] = useState<Me | null>(null);
  const [checking, setChecking] = useState(() => Boolean(tokens.staff()));

  const logout = useCallback(() => {
    tokens.setStaff(null);
    setUser(null);
  }, []);

  // Any 401 (expired or revoked session, deactivated account) ends the session cleanly.
  useEffect(() => {
    onUnauthorized(logout);
    return () => {
      onUnauthorized(null);
    };
  }, [logout]);

  useEffect(() => {
    if (!tokens.staff()) return;
    fetchMe()
      .then(setUser)
      .catch(() => tokens.setStaff(null))
      .finally(() => setChecking(false));
  }, []);

  if (checking) return null;
  const can: Can = (perm) => Boolean(user?.permissions.includes(perm));

  return (
    <ToastProvider>
      {user ? (
        <AuthCtx.Provider value={{ user, can, logout }}>
          <Shell />
        </AuthCtx.Provider>
      ) : (
        <Routes>
          <Route path="*" element={<Login onLogin={setUser} />} />
        </Routes>
      )}
    </ToastProvider>
  );
}

function Shell() {
  const { user, can, logout } = useAuth();
  const nav = NAV.filter((n) => n.show(can));
  const [ver, setVer] = useState("");
  useEffect(() => {
    fetchVersion().then((v) => setVer(v.version)).catch(() => undefined);
  }, []);
  const navigate = useNavigate();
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
          {ver && <div className="a-version">Versi {ver}</div>}
          <div className="a-me">
            <Avatar name={user.name} size={40} />
            <div>
              <b>{user.name}</b>
              <Badge tone="navy"><ShieldCheck size={12} /> {ROLE_LABEL[user.role_code] ?? user.role_code}</Badge>
            </div>
          </div>
          <button className="a-side-btn" onClick={() => { logout(); navigate("/admin"); }}>
            <LogOut size={18} /> Keluar
          </button>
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
