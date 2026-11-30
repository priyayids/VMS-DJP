import { qs, request } from "./client";
import type {
  AttendanceRow, AuditOut, Dashboard, DeviceRow, DocumentOut, IdTypeOut, MasterItem, OcrResult, PersonHit, Me, Page, Presence, ReportPage, RoleOut, Status, UserRow,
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

export const visits = (p: {
  status?: Status; date?: string; date_from?: string; date_to?: string; presence?: Presence; q?: string; limit?: number; offset?: number;
}) =>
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
  name: string; phone: string; email: string; company_name: string; id_type_id?: number; id_number?: string;
}) => request<VisitorOut>("PUT", `/visitors/${id}`, body);
export const documents = (visitorId: number) => request<DocumentOut[]>("GET", `/visitors/${visitorId}/documents`);
export const documentPath = (id: number) => `/documents/${id}/file`;

export type MasterKind = "floors" | "purposes" | "escort-staff" | "device-types" | "device-brands";
export const masters = (kind: MasterKind) => request<MasterItem[]>("GET", `/masters/${kind}`);
export const createMaster = (kind: MasterKind, body: { name: string; description: string | null; sort_order: number }) =>
  request<MasterItem>("POST", `/masters/${kind}`, body);
export const updateMaster = (kind: MasterKind, id: number,
  body: { name: string; description: string | null; sort_order: number }) =>
  request<MasterItem>("PUT", `/masters/${kind}/${id}`, body);
export const deleteMaster = (kind: MasterKind, id: number) => request<void>("DELETE", `/masters/${kind}/${id}`);

export const users = () => request<Page<UserRow>>("GET", "/users?limit=200");
export const createUser = (body: { username: string; name: string; role_id: number; password: string }) =>
  request<UserRow>("POST", "/users", body);
export const updateUser = (id: number, body: { name: string; role_id: number }) =>
  request<UserRow>("PUT", `/users/${id}`, body);
export const deleteUser = (id: number) => request<void>("DELETE", `/users/${id}`);
export const resetPassword = (id: number, password: string) => request<void>("POST", `/users/${id}/password`, { password });
export const roles = () => request<RoleOut[]>("GET", "/roles");
export const permissions = () => request<string[]>("GET", "/permissions");
export const createRole = (body: { code: string; name: string; permissions: string[] }) =>
  request<RoleOut>("POST", "/roles", body);
export const updateRole = (id: number, body: { name: string; permissions: string[] }) =>
  request<RoleOut>("PUT", `/roles/${id}`, body);

export const audit = (p: { from?: string; to?: string; q?: string; action?: string; limit?: number; offset?: number }) =>
  request<Page<AuditOut>>("GET", `/audit${qs(p)}`);
export const auditXlsxPath = (p: { from?: string; to?: string; q?: string; action?: string }) => `/audit/export.xlsx${qs(p)}`;
export const report = (p: { from?: string; to?: string; status?: Status; q?: string; limit?: number; offset?: number }) =>
  request<ReportPage>("GET", `/reports/visits${qs(p)}`);
export const reportXlsxPath = (p: { from?: string; to?: string; status?: Status; q?: string; cols?: string }) => `/reports/visits.xlsx${qs(p)}`;

// Employee guest registration (permission visit.invite): one screen, card and face photo as base64 JPEG files.
export interface InviteBody {
  id_type_id: number; id_number: string; name: string; phone: string; email: string; company: string;
  purpose_id: number; floor_id: number; start_date: string; end_date: string; details: string; document_number: string | null;
  devices: DeviceRow[] | null; escort_visitor_id: number | null; seksi_staff_id: number | null;
  id_card: string; face_photo: string | null;
}
export const invite = (body: InviteBody) => request<{ id: number; ticket_code: string }>("POST", "/visits/invite", body);
export const inviteLookup = (id_type_id: number, id_number: string) =>
  request<OcrResult["returning"]>("POST", "/visits/invite/lookup", { id_type_id, id_number });
/** Identity types with their number rules (the admin never needs the internal codes). */
export const idTypes = () => request<IdTypeOut[]>("GET", "/id-types");
export const searchPeople = (q: string) => request<PersonHit[]>("GET", `/kiosk/people?q=${encodeURIComponent(q)}`);

// Pengguna & Role → Access Keys (permission user.manage): API keys of other systems for /api/integration.
export interface ApiKey { id: number; name: string; allowed_ips: string | null; last_seen_at: string | null; created_at: string }
type ApiKeyBody = { name: string; allowed_ips: string | null };
export const apiKeys = () => request<ApiKey[]>("GET", "/api-keys");
export const createApiKey = (body: ApiKeyBody) => request<ApiKey & { key: string }>("POST", "/api-keys", body);
export const updateApiKey = (id: number, body: ApiKeyBody) => request<ApiKey>("PUT", `/api-keys/${id}`, body);
export const deleteApiKey = (id: number) => request<void>("DELETE", `/api-keys/${id}`);

// Pengguna & Role → Kartu Visitor (permission user.manage): the building-floor VMS connection. Read only while the
// server's .env sets it. Secrets are write-only: null keeps the stored one, "" removes it.
export interface BuildingValues {
  db_host: string | null; db_port: number | null; db_name: string | null; db_user: string | null;
  area_code: string | null; instansi_code: string | null; badge_prefix: string | null;
  media_mode: "http" | "file" | "inline" | "sftp" | null; media_url: string | null; media_dir: string | null;
  sftp_host: string | null; sftp_port: number | null; sftp_user: string | null; sftp_dir: string | null;
  sftp_host_key: string | null;
}
export type BuildingSecret = "db_password" | "sftp_password" | "sftp_key";
export interface BuildingSettings {
  source: "env" | "page";
  can_encrypt: boolean;
  values: BuildingValues;
  secrets: Record<BuildingSecret, "set" | "unreadable" | "empty">;
  updated_at: string | null;
  updated_by: string | null;
}
export interface BuildingStep { passed: boolean | null; what: string; detail: string }
export const buildingSettings = () => request<BuildingSettings>("GET", "/building-settings");
export const saveBuildingSettings = (body: BuildingValues & Partial<Record<BuildingSecret, string | null>>) =>
  request<BuildingSettings>("PUT", "/building-settings", body);
export const testBuildingSettings = () => request<BuildingStep[]>("POST", "/building-settings/test");

// Pengguna & Role → Access Keys: kiosk tokens (permission user.manage).
export interface KioskDevice { id: number; name: string; last_seen_at: string | null; created_at: string }
export const kioskDevices = () => request<KioskDevice[]>("GET", "/kiosk-devices");
export const createKioskDevice = (name: string) => request<KioskDevice & { token: string }>("POST", "/kiosk-devices", { name });
export const updateKioskDevice = (id: number, body: { name: string }) =>
  request<KioskDevice>("PUT", `/kiosk-devices/${id}`, body);
export const deleteKioskDevice = (id: number) => request<void>("DELETE", `/kiosk-devices/${id}`);
