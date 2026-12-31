// Response shapes of the backend (backend/app/**/router.py). Dates are ISO strings.

/** Internal identity-type code: only the kiosk sees it (its texts and scanner choice); requests send id_type_id. */
export type IdType = "KTP" | "SIM" | "NIP" | "PASPOR" | "LAINNYA";
/** An identity type with its number rules, as the server sends it (admin: GET /id-types; kiosk: /kiosk/options). */
export interface IdTypeOut {
  id: number; name: string; format: string; min_length: number; max_length: number;
  charset: "digits" | "alnum" | "alnum_dash";
}
export type Status = "PENDING" | "APPROVED" | "REJECTED" | "CANCELLED";

export interface Ref { id: number; name: string }
export interface Page<T> { items: T[]; total: number }
export interface MasterItem { id: number; name: string; description: string | null; sort_order: number }

export interface Me {
  id: number; name: string; username: string; role_code: string; permissions: string[];
  photo: string | null; last_login_at: string | null; // photo: API path, versioned per upload
}

export interface VisitorBrief { id: number; name: string; id_type_id: number; id_type_name: string; id_number_masked: string }
export interface VisitRow {
  id: number; ticket_code: string; status: Status; start_date: string; end_date: string; visitor: VisitorBrief;
  company: Ref | null; purpose: Ref | null; floor: Ref | null; created_at: string; decided_at: string | null;
  presence: Presence; device_count: number; // > 0: a device form PDF exists
}
/** Never checked in / inside now / checked in before and left. */
export type Presence = "NONE" | "IN" | "OUT";
export interface DeviceRow { type: string; brand: string; purpose: string }
export interface AttendanceOut { id: number; checked_in_at: string; checked_out_at: string | null; escort: Ref | null }
export interface VisitDetail extends VisitRow {
  details: string; document_number: string | null; reject_reason: string | null; decided_by: Ref | null;
  escort: Ref | null; // old visits: a Master Data entry (preselected at the desk)
  escort_person: Ref | null; // the kiosk's pendamping, from visitor data
  registered_by: Ref | null; // the employee who registered the guest in the admin (entry_mode STAFF)
  card_captured: boolean; // an ID card image was taken for this visit (false: the one on file was reused)
  api_key: Ref | null; // the other system that sent it (entry_mode API)
  seksi_pkl: Ref | null; entry_mode: string | null; devices: DeviceRow[];
  attendance: AttendanceOut[]; open_attendance_id: number | null;
}
export interface AttendanceRow {
  id: number; visit_id: number; ticket_code: string; visitor_name: string; company: string | null;
  checked_in_at: string; checked_out_at: string | null; escort: Ref | null;
}

export interface VisitorOut {
  id: number; id_type_id: number; id_type_name: string; id_number_masked: string; name: string; phone: string | null; email: string | null;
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
  pending: number; inside: number; visitors_today: number; month_visits: number;
  last7: { date: string; count: number }[]; pending_list: VisitRow[];
}
export interface ReportPage extends Page<ReportRow> { visits: number; people: number; avg_minutes: number }
/** One check-in of a visit (a visit never checked in: one row, no times). entry_no 0 = no check-in. */
export interface ReportRow {
  id: string; visit_id: number; ticket_code: string; start_date: string; end_date: string; status: Status; visitor_name: string;
  visitor_id_masked: string; company: string | null; purpose: string | null; details: string | null; floor: string | null;
  escort: string | null; check_in: string | null; check_out: string | null; entry_no: number; entry_count: number; device_count: number;
}
export interface AuditOut {
  id: number; at: string; actor_name: string; action: string; entity_type: string; entity_id: number | null;
  detail: Record<string, unknown> | null; description: string | null; entity_name: string | null;
  summary: string; // the plain sentence the log shows, built by the server
}
export interface UserRow {
  id: number; username: string; name: string; role_id: number; role_code: string; active: boolean;
  last_login_at: string | null;
}
export interface RoleOut { id: number; code: string; name: string; is_system: boolean; permissions: string[] }

export interface KioskOptions {
  id_types: (IdTypeOut & { code: IdType })[];
  floors: MasterItem[]; purposes: MasterItem[]; device_types: MasterItem[];
  device_brands: MasterItem[]; seksi_pkl: Ref[]; // Master Data "Seksi PERKASA"
  building_badge_prefix: string | null; // "Kartu Visitor" offered, e.g. "VST-" shown before the typed digits; null: not set up
}
/** A visitor as the kiosk may show it (pendamping search): masked ID, no contact data. */
export interface PersonHit { id: number; name: string; id_type_id: number; id_type_name: string; id_number_masked: string; company: string | null }
export interface LastVisit {
  purpose_id: number | null; floor_id: number | null; details: string; devices: DeviceRow[];
  escort: PersonHit | null; seksi_staff_id: number | null; // pendamping (visitor data), Seksi PERKASA (Master Data)
}
export interface OcrResult {
  fields: Partial<Record<"id_number" | "name" | "birth_date" | "sex" | "nationality", string>>;
  confidence: Record<string, number>; warnings: string[]; document_token: string; card_photo: string;
  returning: { name: string; phone: string | null; email: string | null; company: string | null; last_visit: LastVisit | null; face_photo: string | null; has_id_card: boolean; id_card_photo: string | null } | null;
}
