import { createContext, useContext, useState, type ReactNode } from "react";
import { Navigate, NavLink, Route, Routes, useLocation, useNavigate } from "react-router";
import {
  BookOpenCheck, ClipboardCheck, Database, FileSpreadsheet, LayoutDashboard, LogOut, RotateCcw, ScrollText, ShieldCheck, Users, UserSquare2,
} from "lucide-react";
import "./admin.css";
import { actions, useDb, type Role, type User } from "../prototype/store";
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

export const ROLE_LABEL: Record<Role, string> = { SUPER_ADMIN: "Super Administrator", SEKSI_PKL: "Seksi PKL", SECURITY: "Security" };

interface NavItem { path: string; label: string; icon: typeof LayoutDashboard; roles: Role[]; element: ReactNode }
const ALL: Role[] = ["SUPER_ADMIN", "SEKSI_PKL", "SECURITY"];
const MGMT: Role[] = ["SUPER_ADMIN", "SEKSI_PKL"];

// Same role→menu mapping as legacy Sidebar.js; the real backend must enforce it per endpoint too.
const NAV: NavItem[] = [
  { path: "dashboard", label: "Dashboard", icon: LayoutDashboard, roles: MGMT, element: <Dashboard /> },
  { path: "requests", label: "Persetujuan", icon: ClipboardCheck, roles: MGMT, element: <Requests /> },
  { path: "visits", label: "Kunjungan Hari Ini", icon: BookOpenCheck, roles: ALL, element: <Visits /> },
  { path: "visitors", label: "Pengunjung", icon: UserSquare2, roles: MGMT, element: <Visitors /> },
  { path: "report", label: "Laporan", icon: FileSpreadsheet, roles: MGMT, element: <Report /> },
  { path: "log", label: "Log Aktivitas", icon: ScrollText, roles: MGMT, element: <Log /> },
  { path: "users", label: "Pengguna", icon: Users, roles: ["SUPER_ADMIN"], element: <UsersPage /> },
  { path: "master", label: "Master Data", icon: Database, roles: ["SUPER_ADMIN"], element: <Master /> },
];
export const homeFor = (r: Role) => (r === "SECURITY" ? "/admin/visits" : "/admin/dashboard");

const SESSION = "djp-vms-admin-session";
const AuthCtx = createContext<{ user: User; logout: () => void }>(null!);
export const useAuth = () => useContext(AuthCtx);

export default function AdminApp() {
  const db = useDb();
  const [userId, setUserId] = useState(() => sessionStorage.getItem(SESSION));
  const user = db.users.find((u) => u.id === userId && u.active) ?? null;

  const login = (u: User) => { sessionStorage.setItem(SESSION, u.id); setUserId(u.id); };
  const logout = () => { sessionStorage.removeItem(SESSION); setUserId(null); };

  return (
    <ToastProvider>
      {user ? (
        <AuthCtx.Provider value={{ user, logout }}>
          <Shell />
        </AuthCtx.Provider>
      ) : (
        <Routes>
          <Route path="*" element={<Login onLogin={login} />} />
        </Routes>
      )}
    </ToastProvider>
  );
}

function Shell() {
  const { user, logout } = useAuth();
  const nav = NAV.filter((n) => n.roles.includes(user.role));
  const navigate = useNavigate();
  const loc = useLocation();

  return (
    <div className="a-shell">
      <aside className="a-side">
        <img src="/logo-djp.png" alt="Kementerian Keuangan · Direktorat Jenderal Pajak" className="a-logo" />
        <p className="a-app-name">Buku Tamu Digital</p>
        <nav>
          {nav.map(({ path, label, icon: Icon }) => (
            <NavLink key={path} to={`/admin/${path}`} className={({ isActive }) => (isActive ? "on" : "")}>
              <Icon size={20} strokeWidth={1.9} />
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="a-side-foot">
          <div className="a-proto">PROTOTIPE · data contoh</div>
          <div className="a-me">
            <Avatar name={user.name} size={40} />
            <div>
              <b>{user.name}</b>
              <Badge tone="navy"><ShieldCheck size={12} /> {ROLE_LABEL[user.role]}</Badge>
            </div>
          </div>
          <button className="a-side-btn" onClick={() => { logout(); navigate("/admin"); }}>
            <LogOut size={18} /> Keluar
          </button>
          <button
            className="a-side-btn subtle"
            title="Prototipe: kembalikan data contoh ke awal"
            onClick={() => { if (confirm("Kembalikan semua data contoh ke kondisi awal?")) actions.resetDemo(); }}
          >
            <RotateCcw size={16} /> Reset data contoh
          </button>
        </div>
      </aside>
      <main className="a-main" key={loc.pathname}>
        <Routes>
          {nav.map((n) => <Route key={n.path} path={n.path} element={n.element} />)}
          <Route path="*" element={<Navigate to={homeFor(user.role)} replace />} />
        </Routes>
      </main>
    </div>
  );
}
