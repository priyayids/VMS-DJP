import { ApiError } from "./client";

// Backend `detail` codes → what the desk officer reads. Unknown codes still show the code, for support.
const MESSAGES: Record<string, string> = {
  network: "Tidak dapat terhubung ke server. Periksa jaringan.",
  validation: "Data belum lengkap atau formatnya salah.",
  bad_credentials: "Nama pengguna atau kata sandi salah.",
  wrong_password: "Kata sandi saat ini salah.",
  invalid_token: "Sesi berakhir. Silakan masuk kembali.",
  user_inactive: "Akun dinonaktifkan.",
  forbidden: "Anda tidak memiliki permission untuk tindakan ini.",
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
  self_delete: "Tidak dapat menghapus akun sendiri.",
  system_role_locked: "Role sistem harus tetap dapat mengelola pengguna dan role.",
  system_role_required: "Hanya Super Administrator yang dapat melakukan ini.",
  cannot_grant_unheld: "Anda tidak dapat memberikan izin yang tidak Anda miliki.",
  role_code_taken: "Kode role sudah dipakai.",
  no_devices: "Kunjungan ini tidak membawa perangkat.",
  invalid_document: "Foto identitas sudah kedaluwarsa. Silakan pindai ulang.",
  invalid_image: "Gambar tidak dapat dibaca.",
  image_too_large: "Gambar terlalu besar.",
  too_many_attempts: "Terlalu banyak percobaan masuk yang gagal. Coba lagi dalam 15 menit.",
  rate_limited: "Terlalu banyak permintaan. Tunggu sebentar lalu coba lagi.",
  env_controlled: "Pengaturan ini diatur di file .env server, tidak dapat diubah di sini.",
  settings_key_missing: "Kata sandi tidak dapat disimpan: VMS_SETTINGS_KEY belum diatur di .env server.",
  db_user_required: "Isi pengguna database bila host diisi.",
  invalid_sftp_key: "File kunci SFTP tidak dikenali, atau passphrase salah.",
  sftp_key_needs_passphrase: "Kunci SFTP ini terkunci: isi passphrase-nya di kolom kata sandi SFTP.",
};

export function errorMessage(e: unknown): string {
  if (e instanceof ApiError) return MESSAGES[e.code] ?? `Terjadi kesalahan (${e.code}).`;
  return "Terjadi kesalahan.";
}
