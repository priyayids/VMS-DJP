import { ApiError } from "./client";

// Backend `detail` codes → what the desk officer reads. Unknown codes still show the code, for support.
const MESSAGES: Record<string, string> = {
  network: "Tidak dapat terhubung ke server. Periksa jaringan.",
  validation: "Data belum lengkap atau formatnya salah.",
  bad_credentials: "Nama pengguna atau kata sandi salah.",
  wrong_password: "Kata sandi saat ini salah.",
  invalid_token: "Sesi berakhir. Silakan masuk kembali.",
  user_inactive: "Akun dinonaktifkan.",
  forbidden: "Anda tidak memiliki izin untuk tindakan ini.",
  not_found: "Data tidak ditemukan.",
  ticket_not_found: "Nomor tiket tidak ditemukan.",
  invalid_status: "Status kunjungan sudah berubah. Muat ulang halaman.",
  not_approved: "Kunjungan belum disetujui.",
  outside_dates: "Kunjungan tidak berlaku hari ini.",
  already_inside: "Pengunjung sudah check-in.",
  already_checked_out: "Pengunjung sudah check-out.",
  invalid_reference: "Pilihan tidak valid atau sudah dinonaktifkan.",
  visitor_exists: "Nomor identitas sudah dipakai pengunjung lain.",
  username_taken: "Nama pengguna sudah dipakai.",
  last_admin: "Tidak bisa: ini Super Administrator aktif terakhir.",
  system_role_locked: "Peran sistem harus tetap dapat mengelola pengguna dan peran.",
  system_role_required: "Hanya Super Administrator yang dapat melakukan ini.",
  cannot_grant_unheld: "Anda tidak dapat memberikan izin yang tidak Anda miliki.",
  role_code_taken: "Kode peran sudah dipakai.",
  no_devices: "Kunjungan ini tidak membawa perangkat.",
  invalid_document: "Foto identitas sudah kedaluwarsa. Silakan pindai ulang.",
  invalid_image: "Gambar tidak dapat dibaca.",
  image_too_large: "Gambar terlalu besar.",
};

export function errorMessage(e: unknown): string {
  if (e instanceof ApiError) return MESSAGES[e.code] ?? `Terjadi kesalahan (${e.code}).`;
  return "Terjadi kesalahan.";
}
