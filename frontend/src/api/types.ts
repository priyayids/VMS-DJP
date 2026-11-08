// Response shapes of the backend (backend/app/**/router.py). Dates are ISO strings.

export type IdType = "KTP" | "SIM" | "NIP" | "PASPOR" | "LAINNYA";
export type Status = "PENDING" | "APPROVED" | "REJECTED" | "CANCELLED";

export interface Ref { id: number; name: string }
export interface Page<T> { items: T[]; total: number }
export interface MasterItem { id: number; name: string; description: string | null; active: boolean; sort_order: number }

export interface Me {
  id: number; name: string; username: string; role_code: string; permissions: string[];
  photo: string | null; last_login_at: string | null; // photo: API path, versioned per upload
}

export interface VisitorBrief { id: number; name: string; id_type: IdType; id_number_masked: string }
export interface VisitRow {
  id: number; ticket_code: string; status: Status; start_date: string; end_date: string; visitor: VisitorBrief;
  company: Ref | null; purpose: Ref | null; floor: Ref | null; created_at: string; decided_at: string | null;
}
export interface DeviceRow { type: string; brand: string; purpose: string }
export interface AttendanceOut { id: number; checked_in_at: string; checked_out_at: string | null; escort: Ref | null }
export interface VisitDetail extends VisitRow {
  details: string; document_number: string | null; reject_reason: string | null; decided_by: Ref | null;
  escort: Ref | null; seksi_pkl: Ref | null; entry_mode: string | null; devices: DeviceRow[];
  attendance: AttendanceOut[]; open_attendance_id: number | null;
}
export interface AttendanceRow {
  id: number; visit_id: number; ticket_code: string; visitor_name: string; company: string | null;
  checked_in_at: string; checked_out_at: string | null; escort: Ref | null;
}

export interface VisitorOut {
  id: number; id_type: IdType; id_number_masked: string; name: string; phone: string | null; email: string | null;
  company: Ref | null; needs_review: boolean; review: Review | null; visit_count: number; last_visit_at: string | null;
}
/** Why a visitor is flagged: the field, what is wrong, and the format it should have. */
export interface Review { field: "id_number" | "name"; problem: string; expected: string | null }
export interface VisitorDetail extends VisitorOut {
  visits: { id: number; ticket_code: string; start_date: string; end_date: string; status: Status }[];
}
export interface DocumentOut {
  id: number; kind: "ID_CARD" | "FACE_PHOTO"; source: string; visit_request_id: number | null; captured_at: string;
  width: number | null; height: number | null;
}

export interface Dashboard {
  pending: number; inside: number; expected_today: number; month_visits: number;
  last7: { date: string; count: number }[]; pending_list: VisitRow[];
}
export interface ReportRow {
  id: number; ticket_code: string; start_date: string; end_date: string; status: Status; visitor_name: string;
  visitor_id_masked: string; company: string | null; purpose: string | null; floor: string | null;
  escort: string | null; first_check_in: string | null; last_check_out: string | null; device_count: number;
}
export interface AuditOut {
  id: number; at: string; actor_name: string; action: string; entity_type: string; entity_id: number | null;
  detail: Record<string, unknown> | null; description: string | null; entity_name: string | null;
}
export interface UserRow {
  id: number; username: string; name: string; role_id: number; role_code: string; active: boolean;
  last_login_at: string | null;
}
export interface RoleOut { id: number; code: string; name: string; is_system: boolean; permissions: string[] }

export interface KioskOptions {
  floors: MasterItem[]; purposes: MasterItem[]; escort_staff: MasterItem[]; device_types: MasterItem[];
  device_brands: MasterItem[]; seksi_pkl: Ref[];
}
export interface LastVisit {
  purpose_id: number | null; floor_id: number | null; details: string; devices: DeviceRow[];
  escort_staff_id: number | null; seksi_pkl_user_id: number | null;
}
export interface OcrResult {
  fields: Partial<Record<"id_number" | "name" | "birth_date" | "sex" | "nationality", string>>;
  confidence: Record<string, number>; warnings: string[]; document_token: string;
  returning: { name: string; phone: string | null; email: string | null; company: string | null; last_visit: LastVisit | null; face_photo: string | null } | null;
}
