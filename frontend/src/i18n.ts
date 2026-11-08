import { createContext, useContext } from "react";

export type Lang = "id" | "en";

const dict = {
  "saver.welcome": ["Selamat Datang di", "Welcome to"],
  "saver.title1": ["Direktorat Jenderal", "Directorate General"],
  "saver.title2": ["Pajak", "of Taxes"],
  "saver.cta": ["Sentuh untuk mulai kunjungan", "Touch to start your visit"],
  "saver.prepare": ["Siapkan kartu identitas:", "Please prepare your ID card:"],

  "step.identity": ["Identitas", "Identity"],
  "step.personal": ["Data Diri", "Your Details"],
  "step.visit": ["Kunjungan", "Visit"],
  "step.confirm": ["Konfirmasi", "Confirm"],

  "nav.back": ["Kembali", "Back"],
  "nav.next": ["Lanjut", "Continue"],
  "nav.toReview": ["Simpan & kembali ke ringkasan", "Save & back to summary"],
  "nav.cancel": ["Batal", "Cancel"],

  "idType.NIP": ["Kartu Pegawai (NIP)", "Staff card (NIP)"],
  "idType.NIP.hint": ["Pegawai Kemenkeu / ASN", "Ministry of Finance / civil servant"],
  "idType.LAINNYA": ["Kartu lainnya", "Other ID"],
  "idType.LAINNYA.hint": ["Identitas lain yang berfoto", "Any other ID with a photo"],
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
  "personal.fastTitle": ["Sama seperti kunjungan terakhir?", "Same as your last visit?"],
  "personal.fastSub": ["Gunakan keperluan, lantai, dan perangkat dari kunjungan Anda sebelumnya.", "Reuse the purpose, floor and devices from your previous visit."],
  "personal.fastYes": ["Ya, langsung ke ringkasan", "Yes, go to the summary"],
  "photo.skip": ["Lanjut tanpa foto", "Continue without a photo"],
  "kiosk.notEnrolled": ["Kiosk belum terdaftar", "This kiosk isn't registered"],
  "kiosk.notEnrolledSub": ["Hubungi administrator untuk mendaftarkan perangkat ini.", "Ask the administrator to register this device."],
  "kiosk.offline": ["Tidak terhubung ke server", "Can't reach the server"],
  "kiosk.offlineSub": ["Mencoba lagi…", "Retrying…"],
  "review.desk": ["Pendaftaran belum dapat diproses. Silakan hubungi petugas di meja depan.", "We couldn't complete your registration. Please ask the front desk."],
  "review.expired": ["Foto identitas kedaluwarsa. Silakan pindai ulang kartu.", "The ID image expired. Please scan your card again."],
  "idType.scanned": ["Dipindai otomatis", "Scanned automatically"],
  "idType.photographed": ["Difoto kamera", "Photographed"],
  "idType.title": ["Pilih kartu identitas", "Choose your ID card"],
  "idType.sub": ["Pilih salah satu kartu yang Anda bawa.", "Choose one of the cards you have with you."],
  "idType.KTP": ["KTP", "Indonesian ID (KTP)"],
  "idType.KTP.hint": ["Kartu Tanda Penduduk", "Resident identity card"],
  "idType.SIM": ["SIM", "Driving Licence (SIM)"],
  "idType.SIM.hint": ["Surat Izin Mengemudi", "Indonesian driving licence"],
  "idType.PASPOR": ["Paspor", "Passport"],
  "idType.PASPOR.hint": ["WNA atau WNI · halaman data difoto", "Foreign or Indonesian · data page photographed"],

  "scan.title": ["Masukkan kartu ke pemindai", "Insert your card into the scanner"],
  "scan.sub": ["Data Anda akan terisi otomatis.", "Your details will be filled in automatically."],
  "scan.step1": ["Sisi kartu yang ada foto menghadap ke atas", "Photo side of the card facing up"],
  "scan.step2": ["Ratakan sisi kiri kartu dengan tanda ▼", "Line up the card's left edge with the ▼ mark"],
  "scan.step3": ["Dorong pelan sampai kartu ditarik masuk", "Push gently until the card is pulled in"],
  "scan.alignHint": ["Ratakan kiri dengan tanda ▼", "Line up left with the ▼ mark"],
  "scan.waiting": ["Menunggu kartu…", "Waiting for card…"],
  "scan.reading": ["Membaca data kartu…", "Reading card data…"],
  "scan.failed": ["Kartu belum terbaca", "We couldn't read the card"],
  "scan.failedSub": ["Pastikan kartu bersih dan tidak tertutup, lalu coba lagi.", "Make sure the card is clean and uncovered, then try again."],
  "scan.retry": ["Pindai ulang", "Scan again"],
  "scan.manual": ["Isi data secara manual", "Enter details manually"],

  "personal.title": ["Periksa data Anda", "Check your details"],
  "personal.subOcr": ["Data diambil dari kartu. Sentuh kolom untuk mengubah jika ada yang keliru.", "Filled from your card. Tap a field to correct anything that's wrong."],
  "personal.subManual": ["Isi data sesuai kartu identitas Anda.", "Fill in your details as shown on your ID card."],
  "personal.welcomeBack": ["Selamat datang kembali, {name}. Data kontak sudah kami isikan.", "Welcome back, {name}. We've filled in your contact details."],
  "personal.fromCard": ["dari kartu · periksa", "from card · please check"],
  "f.name": ["Nama lengkap", "Full name"],
  "f.idNumber.KTP": ["NIK", "NIK (ID number)"],
  "f.idNumber.SIM": ["NIK / Nomor SIM", "NIK / licence number"], // SIM since 2024 carries the NIK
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
  "ticket.sub": ["Simpan nomor tiket di bawah ini untuk kunjungan Anda.", "Keep the ticket number below for your visit."],
  "ticket.label": ["Nomor tiket", "Ticket number"],
  "ticket.next": ["Langkah berikutnya", "Next steps"],
  "ticket.step1": ["Foto atau catat nomor tiket", "Take a photo of the ticket number or write it down"],
  "ticket.step1.sub": ["Nomor ini dipakai saat masuk dan keluar gedung.", "You need it to enter and leave the building."],
  "ticket.step2": ["Datang ke meja resepsionis", "Go to the reception desk"],
  "ticket.step2.sub": ["Sebutkan atau tunjukkan nomor tiket kepada petugas keamanan.", "Tell or show the ticket number to the security officer."],
  "ticket.step3": ["Tunggu persetujuan", "Wait for approval"],
  "ticket.step3.sub": ["Kunjungan dapat dimulai setelah disetujui.", "Your visit can start once it is approved."],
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
  "err.sim": ["NIK (16 digit) atau nomor SIM (14 digit)", "NIK (16 digits) or licence number (14 digits)"],
  "err.passport": ["Nomor paspor 6–9 huruf/angka", "Passport number is 6–9 letters/digits"],
  "err.phone": ["Contoh: 0812 3456 7890", "e.g. 0812 3456 7890"],
  "err.email": ["Format email belum benar", "Email format looks wrong"],
  "err.dates": ["Tanggal akhir tidak boleh sebelum tanggal mulai", "End date can't be before start date"],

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
