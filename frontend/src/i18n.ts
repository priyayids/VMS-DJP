import { createContext, useContext } from "react";

export type Lang = "id" | "en";

const dict = {
  "saver.welcome": ["Selamat Datang di", "Welcome to"],
  "saver.title1": ["Direktorat Jenderal", "Directorate General"],
  "saver.title2": ["Pajak", "of Taxes"],
  "saver.cta": ["Sentuh untuk mulai kunjungan", "Touch to start your visit"],
  "saver.prepare": ["Siapkan", "Please prepare your"],

  "step.identity": ["Identitas", "Identity"],
  "step.personal": ["Data Diri", "Your Details"],
  "step.visit": ["Kunjungan", "Visit"],
  "step.confirm": ["Konfirmasi", "Confirm"],

  "nav.back": ["Kembali", "Back"],
  "nav.next": ["Lanjut", "Continue"],
  "nav.toReview": ["Simpan & kembali ke ringkasan", "Save & back to summary"],
  "nav.cancel": ["Batal", "Cancel"],

  "idType.NIP": ["NIP", "Civil servant ID (NIP)"],
  "idType.NIP.hint": ["Kartu pegawai / ASN", "Government employee card"],
  "idType.LAINNYA": ["Lainnya", "Other ID"],
  "idType.LAINNYA.hint": ["Kartu identitas lain (difoto)", "Any other ID card (photographed)"],
  "f.idNumber.NIP": ["NIP", "NIP (employee number)"],
  "f.idNumber.LAINNYA": ["Nomor identitas", "ID number"],
  "err.nip": ["NIP harus 18 digit", "NIP must be 18 digits"],
  "err.other": ["Nomor identitas 3–30 huruf/angka", "ID number is 3–30 letters/digits"],
  "scan.agentDown": ["Pemindai tidak tersedia", "Scanner unavailable"],
  "scan.agentDownSub": ["Layanan pemindai tidak berjalan. Gunakan kamera untuk memotret kartu.", "The scanner service isn't running. Use the camera to photograph your card."],
  "scan.off": ["Pemindai mati", "Scanner is off"],
  "scan.offSub": ["Tekan tombol pada pemindai selama 3 detik hingga lampu hijau.", "Hold the scanner button for 3 seconds until the light turns green."],
  "scan.ready": ["Pemindai siap", "Scanner ready"],
  "scan.useCamera": ["Foto kartu dengan kamera", "Photograph the card instead"],
  "scan.cameraTitle": ["Foto kartu identitas", "Photograph your ID card"],
  "scan.cameraSub": ["Pegang kartu di dalam bingkai, sisi berisi data menghadap kamera.", "Hold the card inside the frame, data side facing the camera."],
  "scan.manualTitle": ["Foto kartu untuk arsip", "Photograph the card for our records"],
  "scan.manualSub": ["Kartu tetap difoto sebagai arsip. Anda akan mengisi data sendiri.", "The card is still photographed for our records. You'll type your details yourself."],
  "scan.capture": ["Ambil foto kartu", "Take card photo"],
  "scan.noCam": ["Kamera tidak tersedia", "Camera unavailable"],
  "scan.noCamSub": ["Silakan hubungi petugas di meja depan.", "Please ask the front desk for help."],
  "scan.unreadable": ["Kartu tidak terbaca", "Card could not be read"],
  "scan.unreadableSub": ["Coba pindai ulang atau foto kartu dengan kamera.", "Scan again or photograph the card."],
  "scan.cardTimeout": ["Belum ada kartu", "No card yet"],
  "personal.check": ["periksa kembali", "please check"],
  "personal.warn": ["Beberapa data perlu Anda periksa kembali.", "Please double-check the highlighted details."],
  "personal.keptContact": ["kontak tersimpan", "saved contact"],
  "personal.changeContact": ["Ubah kontak", "Change contact"],
  "personal.fastTitle": ["Sama seperti kunjungan terakhir?", "Same as your last visit?"],
  "personal.fastSub": ["Gunakan keperluan, lantai, dan perangkat dari kunjungan Anda sebelumnya.", "Reuse the purpose, floor and devices from your previous visit."],
  "personal.fastYes": ["Ya, langsung ke ringkasan", "Yes, go to the summary"],
  "photo.skip": ["Lanjut tanpa foto", "Continue without a photo"],
  "kiosk.notEnrolled": ["Kiosk belum terdaftar", "This kiosk isn't registered"],
  "kiosk.notEnrolledSub": ["Hubungi administrator untuk mendaftarkan perangkat ini.", "Ask the administrator to register this device."],
  "kiosk.offline": ["Tidak terhubung ke server", "Can't reach the server"],
  "kiosk.offlineSub": ["Mencoba lagi…", "Retrying…"],
  "review.expired": ["Foto identitas kedaluwarsa. Silakan pindai ulang kartu.", "The ID image expired. Please scan your card again."],
  "idType.title": ["Pilih kartu identitas", "Choose your ID card"],
  "idType.sub": ["Kartu akan dipindai untuk mengisi data Anda secara otomatis.", "Your card will be scanned to fill in your details automatically."],
  "idType.KTP": ["KTP", "Indonesian ID (KTP)"],
  "idType.KTP.hint": ["Kartu Tanda Penduduk", "Resident identity card"],
  "idType.SIM": ["SIM", "Driving Licence (SIM)"],
  "idType.SIM.hint": ["Surat Izin Mengemudi", "Indonesian driving licence"],
  "idType.PASPOR": ["Paspor", "Passport"],
  "idType.PASPOR.hint": ["Untuk WNA atau WNI", "For foreign or Indonesian citizens"],

  "scan.title": ["Letakkan kartu pada pemindai", "Place your card on the scanner"],
  "scan.sub": ["Posisikan kartu menghadap ke bawah, rata dengan sudut pemindai.", "Card facing down, aligned with the scanner corner."],
  "scan.waiting": ["Menunggu kartu…", "Waiting for card…"],
  "scan.reading": ["Membaca data kartu…", "Reading card data…"],
  "scan.failed": ["Kartu belum terbaca", "We couldn't read the card"],
  "scan.failedSub": ["Pastikan kartu bersih dan tidak tertutup, lalu coba lagi.", "Make sure the card is clean and uncovered, then try again."],
  "scan.retry": ["Pindai ulang", "Scan again"],
  "scan.manual": ["Isi data secara manual", "Enter details manually"],
  "scan.protoOk": ["Simulasi: kartu terbaca", "Simulate: card read"],
  "scan.protoFail": ["Simulasi: gagal baca", "Simulate: read failed"],

  "personal.title": ["Periksa data Anda", "Check your details"],
  "personal.subOcr": ["Data diambil dari kartu. Sentuh kolom untuk mengubah jika ada yang keliru.", "Filled from your card. Tap a field to correct anything that's wrong."],
  "personal.subManual": ["Isi data sesuai kartu identitas Anda.", "Fill in your details as shown on your ID card."],
  "personal.welcomeBack": ["Selamat datang kembali, {name}. Data kontak sudah kami isikan.", "Welcome back, {name}. We've filled in your contact details."],
  "personal.fromCard": ["dari kartu · periksa", "from card · please check"],
  "f.name": ["Nama lengkap", "Full name"],
  "f.idNumber.KTP": ["NIK", "NIK (ID number)"],
  "f.idNumber.SIM": ["Nomor SIM", "Licence number"],
  "f.idNumber.PASPOR": ["Nomor paspor", "Passport number"],
  "f.phone": ["Nomor HP", "Mobile number"],
  "f.email": ["Email", "Email"],
  "f.company": ["Instansi / Perusahaan", "Organisation / Company"],

  "photo.title": ["Foto wajah", "Face photo"],
  "photo.sub": ["Lihat ke kamera dan posisikan wajah di dalam bingkai.", "Look at the camera and keep your face inside the frame."],
  "photo.take": ["Ambil foto", "Take photo"],
  "photo.retake": ["Ulangi", "Retake"],
  "photo.noCam": ["Kamera tidak tersedia", "Camera unavailable"],
  "photo.noCamSub": ["Hubungi petugas resepsionis untuk bantuan.", "Please ask the reception staff for help."],
  "photo.protoFake": ["Simulasi: gunakan foto contoh", "Simulate: use sample photo"],

  "visit.title": ["Tujuan kunjungan", "Purpose of visit"],
  "visit.purpose": ["Keperluan", "Purpose"],
  "visit.floor": ["Lantai tujuan", "Destination floor"],
  "visit.date": ["Tanggal kunjungan", "Visit date"],
  "visit.today": ["Hari ini", "Today"],
  "visit.multi": ["Beberapa hari", "Several days"],
  "visit.from": ["Dari", "From"],
  "visit.to": ["Sampai", "Until"],
  "visit.details": ["Detail keperluan", "Visit details"],
  "visit.detailsPh": ["Contoh: Rapat koordinasi dengan Subdit X", "e.g. Coordination meeting with Sub-directorate X"],
  "visit.addDoc": ["Tambah nomor surat / dokumen (opsional)", "Add letter / document number (optional)"],
  "visit.doc": ["Nomor surat / dokumen", "Letter / document number"],

  "dev.title": ["Membawa perangkat ke Data Center?", "Bringing devices into the Data Center?"],
  "dev.sub": ["Misalnya laptop, server, atau peralatan jaringan.", "For example laptops, servers or network equipment."],
  "dev.no": ["Tidak", "No"],
  "dev.yes": ["Ya, membawa perangkat", "Yes, I'm bringing devices"],
  "dev.item": ["Perangkat {n}", "Device {n}"],
  "dev.type": ["Jenis barang", "Item type"],
  "dev.brand": ["Merk", "Brand"],
  "dev.purpose": ["Keperluan", "Purpose"],
  "dev.add": ["Tambah perangkat", "Add device"],
  "dev.remove": ["Hapus", "Remove"],
  "dev.staff": ["Staf pendamping", "Accompanying staff"],
  "dev.seksi": ["Seksi PKL", "Seksi PKL"],
  "dev.choose": ["Pilih…", "Choose…"],

  "review.title": ["Periksa sekali lagi", "One last check"],
  "review.sub": ["Pastikan semua data benar sebelum dikirim.", "Make sure everything is correct before submitting."],
  "review.edit": ["Ubah", "Edit"],
  "review.none": ["Tidak membawa perangkat", "No devices"],
  "review.submit": ["Kirim pendaftaran", "Submit registration"],
  "review.sending": ["Mengirim…", "Submitting…"],
  "review.failed": ["Gagal mengirim. Periksa koneksi lalu coba lagi.", "Couldn't submit. Check the connection and try again."],

  "ticket.title": ["Pendaftaran berhasil", "Registration complete"],
  "ticket.sub": ["Simpan nomor tiket Anda", "Keep your ticket number"],
  "ticket.label": ["Nomor tiket", "Ticket number"],
  "ticket.next": ["Foto atau tunjukkan kode ini kepada <b>petugas keamanan</b> di meja resepsionis. Kunjungan dapat dimulai setelah <b>disetujui</b>.", "Take a photo of this code or show it to the <b>security officer</b> at reception. Your visit can start once it is <b>approved</b>."],
  "ticket.back": ["Kembali ke layar awal dalam {s} detik", "Returning to start in {s} s"],
  "ticket.done": ["Selesai", "Done"],

  "idle.title": ["Masih di sana?", "Are you still there?"],
  "idle.sub": ["Demi keamanan data, sesi akan diakhiri dalam {s} detik.", "To protect your data, this session will end in {s} s."],
  "idle.stay": ["Lanjutkan", "Continue"],
  "idle.end": ["Akhiri sesi", "End session"],

  "err.required": ["Wajib diisi", "Required"],
  "err.pick": ["Silakan pilih salah satu", "Please choose one"],
  "err.name": ["Nama minimal 3 huruf", "At least 3 letters"],
  "err.nik": ["NIK harus 16 digit", "NIK must be 16 digits"],
  "err.sim": ["Nomor SIM 14–16 digit", "Licence number is 14–16 digits"],
  "err.passport": ["Nomor paspor 6–9 huruf/angka", "Passport number is 6–9 letters/digits"],
  "err.phone": ["Contoh: 0812 3456 7890", "e.g. 0812 3456 7890"],
  "err.email": ["Format email belum benar", "Email format looks wrong"],
  "err.dates": ["Tanggal akhir tidak boleh sebelum tanggal mulai", "End date can't be before start date"],

  "proto.badge": ["PROTOTIPE · data contoh", "PROTOTYPE · sample data"],
} satisfies Record<string, [string, string]>;

export type Key = keyof typeof dict;

export function translate(lang: Lang, key: string, vars?: Record<string, string | number>) {
  const entry = (dict as Record<string, [string, string]>)[key];
  let s = entry ? entry[lang === "id" ? 0 : 1] : key;
  if (vars) for (const [k, v] of Object.entries(vars)) s = s.replace(`{${k}}`, String(v));
  return s;
}

export const LangContext = createContext<{ lang: Lang; setLang: (l: Lang) => void }>({
  lang: "id",
  setLang: () => {},
});

export function useT() {
  const { lang } = useContext(LangContext);
  return (key: string, vars?: Record<string, string | number>) => translate(lang, key, vars);
}
