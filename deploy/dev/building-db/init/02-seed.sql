-- Mock data for the building-floor VMS. Every name, NIK, phone and path is invented.
-- Value formats we do not know yet are guesses, marked "mock:"; replace them when the real values arrive.
-- "Today" rows use CURDATE() at first start: reseed (down -v, up) to test on another day.
USE vms_kpdjpnew;

-- Building sections. As on site (2026-12-11): visitor_areaID holds branch_code, not branch_ID; DJP is A-0003
-- (VMS_BUILDING_AREA_ID=A-0003).
INSERT INTO sets_branch (branch_ID, branch_code, branch_title, branch_address, branch_desc, branch_logo, branch_input, branch_flag, branch_path) VALUES
(1, 'A-0001', 'GEDUNG UTAMA', 'Jl. Contoh Raya No. 1, Jakarta', 'Seksi gedung utama', '', 1, 1, 'gda'),
(3, 'A-0003', 'GEDUNG Bhakti', 'Jl. Contoh Raya No. 1, Jakarta', 'Seksi gedung DJP', '', 1, 1, 'gdb'),
(4, 'A-0004', 'GEDUNG Cakti', 'Jl. Contoh Raya No. 3, Jakarta', 'Seksi gedung C (tidak aktif)', '', 1, 0, 'gdc');

INSERT INTO sets_floor (floorID, floor_areaID, floor_title, floor_desc, floor_input, floor_flag) VALUES
(1, 'A-0003', 'Lantai 1', 'Lobi', 'admin', 1),
(2, 'A-0003', 'Lantai 5', 'Data Center', 'admin', 1),
(3, 'A-0003', 'Lantai 6', 'Kantor', 'admin', 1),
(4, 'A-0001', 'Lantai 1', 'Lobi', 'admin', 1),
(5, 'A-0001', 'Lantai 3', 'Kantor', 'admin', 1);

INSERT INTO sets_instansi (instansID, instans_areaID, instans_floorID, instans_title, instans_desc, instans_input, instans_flag) VALUES
(1, 'A-0003', '2', 'Data Center DJP', 'Instansi tujuan kiosk', 'admin', 1),
(2, 'A-0003', '3', 'Kantor Umum', '', 'admin', 1),
(3, 'A-0001', '5', 'Instansi Lain', '', 'admin', 1);

INSERT INTO sets_category (catID, catBranch_code, cat_title, cat_desc, cat_icon, cat_input, cat_flag) VALUES
(1, 'A-0003', 'Umum', '', '', 1, 1),
(2, 'A-0003', 'Vendor', '', '', 1, 1),
(3, 'A-0001', 'Umum', '', '', 1, 1);

INSERT INTO sets_visitor_purpose (visitpurposeID, visitpurpose_title, visitpurpose_desc, visitpurpose_input, visitpurpose_flag) VALUES
(1, 'Rapat', '', 'admin', 1),
(2, 'Kunjungan Dinas', '', 'admin', 1),
(3, 'Perbaikan / Maintenance', '', 'admin', 1),
(4, 'Pengiriman Barang', '', 'admin', 1),
(5, 'Lainnya', '', 'admin', 1);

-- Visits. d = day offset from today; cout NULL = still inside.
-- As on site: badge "VST-<4 digits>", area = branch_code, floor/instansi as numeric IDs in text, not-out checkout =
-- zero date, flag 0 while inside. mock: flag 1 after checkout (not seen yet). visitor_code is the real 4-digit
-- zero-padded format ("0001"; one code per visit, n = 1..14 in row order).
CREATE TEMPORARY TABLE mock (
  n INT AUTO_INCREMENT PRIMARY KEY, badge VARCHAR(20), nik VARCHAR(50), name VARCHAR(200), phone VARCHAR(100),
  company VARCHAR(200), area VARCHAR(10), floor VARCHAR(10), inst VARCHAR(10), purpose VARCHAR(10),
  d INT, cin TIME, cout TIME NULL
);
INSERT INTO mock (badge, nik, name, phone, company, area, floor, inst, purpose, d, cin, cout) VALUES
-- DJP section, inside now: the happy path
('VST-0001', '3171010101900001', 'Budi Santoso',      '081200000001', 'PT Contoh Teknologi', 'A-0003', '2', '1', '3', 0, '08:05', NULL),
('VST-0002', '3171010202910002', 'Siti Aminah',       '081200000002', 'CV Maju Bersama',     'A-0003', '2', '1', '1', 0, '08:20', NULL),
('VST-0004', '3273010303920003', 'Agus Pratama',      '+6281200000003','PT Data Prima',      'A-0003', '2', '1', '3', 0, '09:00', NULL),
('VST-0005', '3578010404930004', 'Dewi Lestari',      '081200000004', 'Universitas Contoh',  'A-0003', '3', '2', '2', 0, '09:15', NULL),
('VST-0007', 'C1234567',         'John Doe',          '081200000005', 'Example Ltd',         'A-0003', '2', '1', '1', 0, '09:30', NULL),  -- passport, not a NIK
('VST-0008', '3171010505940005', 'Rina Wijaya',       '0812-0000-0006','PT Contoh Teknologi','A-0003', '2', '1', '4', 0, '10:00', NULL),  -- phone with dashes
('VST-0011', '3171010606950006', 'Hendra Gunawan',    '081200000007', 'PT Jaringan Nusantara','A-0003','2', '1', '3', 0, '10:10', NULL),
-- badge reused today: first holder left, a second person holds it now (codes 0008 checked out, 0009 Joko)
('VST-0003', '3171010707960007', 'Eko Saputra',       '081200000008', 'PT Kurir Cepat',      'A-0003', '1', '2', '4', 0, '07:30', '08:00'),
('VST-0003', '3171010808970008', 'Joko Susilo',       '081200000009', 'PT Data Prima',       'A-0003', '2', '1', '3', 0, '08:45', NULL),
-- checked out today, badge not reassigned: must find nothing
('VST-0006', '3171010909980009', 'Maya Sari',         '081200000010', 'CV Maju Bersama',     'A-0003', '2', '1', '1', 0, '07:00', '07:45'),
-- yesterday, never checked out: must find nothing today
('VST-0009', '3171011010990010', 'Andi Firmansyah',   '081200000011', 'PT Contoh Teknologi', 'A-0003', '2', '1', '3', -1, '13:00', NULL),
('VST-0001', '3171011111800011', 'Wahyu Hidayat',     '081200000012', 'PT Lama',             'A-0003', '2', '1', '3', -1, '09:00', '17:00'),
-- other building section, same badge numbers: must not leak into the DJP kiosk
('VST-0001', '3171011212810012', 'Fajar Nugroho',     '081200000013', 'PT Sebelah',          'A-0001', '5', '3', '1', 0, '08:10', NULL),
('VST-0012', '3171011313820013', 'Lina Marlina',      '081200000014', 'PT Sebelah',          'A-0001', '5', '3', '2', 0, '08:30', NULL);

INSERT INTO sets_transvisitor (
  visitor_code, visitor_numbadge, visitor_identitynumber, visitor_chipnumber, visitor_fullname, visitor_address,
  visitor_country, visitor_phone, visitor_company, visitor_expirationdate, visitor_person, visitor_qty,
  visitor_areaID, visitor_floorID, visitor_instancID, visitor_categorID, visitor_purposeID, visitor_placeDestination,
  visitor_remark, visitor_remark_rcp, visitor_date, visitor_imgktp, visitor_imgreal, visitor_checkIn, visitor_checkOut,
  visitor_timing, visitor_input, visitor_flag, visitor_remarksfile, visitor_no_dinas, visitor_no_plat)
SELECT
  LPAD(n, 4, '0'), badge, nik, '', name, 'Jl. Contoh No. 1, Jakarta',
  'Indonesia', phone, company, TIMESTAMP(CURDATE() + INTERVAL d DAY, '23:59:59'), 'Petugas Contoh', '1',
  area, floor, inst, '1', purpose, 'Ruang tujuan',
  'mock', '', CURDATE() + INTERVAL d DAY,
  -- imgreal is relative to their app folder, with the visitor's name in the file name (spaces, apostrophes):
  -- "dir_uploads/visitor/area_3/webcam/<NAME>-<hex>.png". Every row points at the two sample
  -- files in deploy/dev/building-db/media/ so the image modes can be tested
  'MOCK KTP-47FLxwMXRJ.jpeg',  -- as on site: the file name only, the file is in area_3/card/
  'dir_uploads/visitor/area_3/webcam/MOCK FACE O''NEIL-6b1ba622b2ef7.jpeg',
  TIMESTAMP(CURDATE() + INTERVAL d DAY, cin), IFNULL(TIMESTAMP(CURDATE() + INTERVAL d DAY, cout), '0000-00-00 00:00:00'),
  TIMESTAMP(CURDATE() + INTERVAL d DAY, cin), 'resepsionis', IF(cout IS NULL, 0, 1), '', '', ''
FROM mock ORDER BY n;

DROP TEMPORARY TABLE mock;
