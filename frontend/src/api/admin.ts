import { qs, request } from "./client";
import type {
  AttendanceRow, AuditOut, Dashboard, DocumentOut, MasterItem, Me, Page, ReportRow, RoleOut, Status, UserRow,
  VisitDetail, VisitRow, VisitorDetail, VisitorOut,
} from "./types";

export const login = (username: string, password: string, remember: boolean) =>
  request<{ access_token: string; user: Me }>("POST", "/auth/login", { username, password, remember }, "none");
export const me = () => request<Me>("GET", "/auth/me");
export const setMyPhoto = (image: string) => request<Me>("PUT", "/auth/me/photo", { image });
export const removeMyPhoto = () => request<Me>("DELETE", "/auth/me/photo");
export const changeMyPassword = (current_password: string, new_password: string, remember: boolean) =>
  request<{ access_token: string }>("POST", "/auth/me/password", { current_password, new_password, remember });

export const dashboard = () => request<Dashboard>("GET", "/dashboard");

export const visits = (p: { status?: Status; date?: string; q?: string; limit?: number; offset?: number }) =>
  request<Page<VisitRow>>("GET", `/visits${qs(p)}`);
export const visit = (id: number) => request<VisitDetail>("GET", `/visits/${id}`);
export const visitByTicket = (code: string) => request<VisitDetail>("GET", `/visits/by-ticket/${encodeURIComponent(code)}`);
export const approve = (id: number) => request<VisitDetail>("POST", `/visits/${id}/approve`);
export const reject = (id: number, reason: string) => request<VisitDetail>("POST", `/visits/${id}/reject`, { reason });
export const approveCheckIn = (id: number, escort_staff_id: number) =>
  request<VisitDetail>("POST", `/visits/${id}/approve-checkin`, { escort_staff_id });
export const checkIn = (id: number, escort_staff_id: number) =>
  request<VisitDetail>("POST", `/visits/${id}/checkin`, { escort_staff_id });
export const checkOut = (attendanceId: number) => request<VisitDetail>("POST", `/attendance/${attendanceId}/checkout`);
export const attendance = (state: "inside" | "left_today") => request<AttendanceRow[]>("GET", `/attendance?state=${state}`);
export const deviceFormPath = (id: number) => `/visits/${id}/device-form.pdf`;

export const visitors = (p: { q?: string; limit?: number; offset?: number }) =>
  request<Page<VisitorOut>>("GET", `/visitors${qs(p)}`);
export const visitorDetail = (id: number) => request<VisitorDetail>("GET", `/visitors/${id}`);
export const revealIdNumber = (id: number) => request<{ id_number: string }>("GET", `/visitors/${id}/id-number`);
export const editVisitor = (id: number, body: {
  name: string; phone: string; email: string; company_name: string; id_type?: string; id_number?: string;
}) => request<VisitorOut>("PUT", `/visitors/${id}`, body);
export const documents = (visitorId: number) => request<DocumentOut[]>("GET", `/visitors/${visitorId}/documents`);
export const documentPath = (id: number) => `/documents/${id}/file`;

export type MasterKind = "floors" | "purposes" | "escort-staff" | "device-types" | "device-brands";
export const masters = (kind: MasterKind, includeInactive = false) =>
  request<MasterItem[]>("GET", `/masters/${kind}${qs({ include_inactive: includeInactive || undefined })}`);
export const createMaster = (kind: MasterKind, body: { name: string; description: string | null; sort_order: number }) =>
  request<MasterItem>("POST", `/masters/${kind}`, body);
export const updateMaster = (kind: MasterKind, id: number,
  body: { name: string; description: string | null; sort_order: number; active: boolean }) =>
  request<MasterItem>("PUT", `/masters/${kind}/${id}`, body);

export const users = () => request<Page<UserRow>>("GET", "/users?limit=200");
export const createUser = (body: { username: string; name: string; role_id: number; password: string }) =>
  request<UserRow>("POST", "/users", body);
export const updateUser = (id: number, body: { name: string; role_id: number; active: boolean }) =>
  request<UserRow>("PUT", `/users/${id}`, body);
export const resetPassword = (id: number, password: string) => request<void>("POST", `/users/${id}/password`, { password });
export const roles = () => request<RoleOut[]>("GET", "/roles");
export const permissions = () => request<string[]>("GET", "/permissions");
export const createRole = (body: { code: string; name: string; permissions: string[] }) =>
  request<RoleOut>("POST", "/roles", body);
export const updateRole = (id: number, body: { name: string; permissions: string[] }) =>
  request<RoleOut>("PUT", `/roles/${id}`, body);

export const audit = (p: { from?: string; to?: string; q?: string; action?: string; limit?: number; offset?: number }) =>
  request<Page<AuditOut>>("GET", `/audit${qs(p)}`);
export const report = (p: { from?: string; to?: string; status?: Status; q?: string; limit?: number; offset?: number }) =>
  request<Page<ReportRow>>("GET", `/reports/visits${qs(p)}`);
export const reportXlsxPath = (p: { from?: string; to?: string; status?: Status; q?: string }) => `/reports/visits.xlsx${qs(p)}`;
