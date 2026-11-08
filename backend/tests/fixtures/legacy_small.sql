-- SYNTHETIC legacy fixture: table definitions copied from the legacy schema; every row below is invented.
CREATE TABLE `tbl_master_accompanying_staff` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `uuid` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `staff_name` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `username` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE `tbl_master_device_brand` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `uuid` char(36) CHARACTER SET utf8 COLLATE utf8_bin NOT NULL,
  `device_brand` varchar(255) DEFAULT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uuid` (`uuid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;
CREATE TABLE `tbl_master_device_type` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `uuid` char(36) CHARACTER SET utf8 COLLATE utf8_bin NOT NULL,
  `device_type` varchar(255) DEFAULT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uuid` (`uuid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;
CREATE TABLE `tbl_master_floor` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `uuid` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `floor` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `description` text COLLATE utf8mb4_unicode_ci,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE `tbl_master_visit_purpose` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `uuid` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `visit_purpose` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE `tbl_user` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `uuid` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `password` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `name` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `username` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `usergroup` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `id_card` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `picture` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE `tbl_user_log` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `uuid` varchar(255) DEFAULT NULL,
  `timestamps` datetime DEFAULT NULL,
  `username` varchar(255) DEFAULT NULL,
  `activity` varchar(255) DEFAULT NULL,
  `environment` varchar(255) DEFAULT NULL,
  `description` varchar(255) DEFAULT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;
CREATE TABLE `tbl_visit_request` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `uuid` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `visitor_uuid` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `company` varchar(45) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `ticket_number` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `start_date` datetime DEFAULT NULL,
  `end_date` datetime DEFAULT NULL,
  `visit_purpose` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `floor` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `work_unit` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `department` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `document_number` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `details` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `status` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `accompanying_staff` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `accompanying_staff_document` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `seksi_pkl` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `daftar_perangkat` json DEFAULT NULL,
  `check_in_time` datetime DEFAULT NULL,
  `check_out_time` datetime DEFAULT NULL,
  `device_form_pdf_url` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `created_at` datetime DEFAULT NULL,
  `updated_at` datetime DEFAULT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE `tbl_visitor` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `uuid` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `identity_type` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `identity_number` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `name` varchar(50) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `address` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `company` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `phone_number` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `email` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `picture` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `identity_card` varchar(200) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE `tbl_visitor_check` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `uuid` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `visitor_uuid` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `company` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `ticket_number` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `visit_purpose` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `accompanying_staff` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `check_in_time` datetime DEFAULT NULL,
  `check_out_time` datetime DEFAULT NULL,
  `created_at` datetime DEFAULT NULL,
  `updated_at` datetime DEFAULT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

INSERT INTO tbl_user VALUES
 (1,'u-1','$2a$04$xRz08yeJP4njX23zejXx1u.tvE8msgFIpxqYAr.Cpy0tqggCaM/N6','Admin Satu','admin1','Super Administrator',NULL,NULL,'2025-01-01 08:00:00','2025-01-01 08:00:00'),
 (2,'u-2','$2a$04$xRz08yeJP4njX23zejXx1u.tvE8msgFIpxqYAr.Cpy0tqggCaM/N6','Mohammad Yusuf Arief','pkl1','Seksi PKL',NULL,NULL,'2025-01-01 08:00:00','2025-01-01 08:00:00'),
 (3,'u-3','$2a$04$xRz08yeJP4njX23zejXx1u.tvE8msgFIpxqYAr.Cpy0tqggCaM/N6','Muhammad  Naafi` Contoh','pkl2','Seksi PKL',NULL,NULL,'2025-01-01 08:00:00','2025-01-01 08:00:00'),
 (4,'u-4','$2a$04$xRz08yeJP4njX23zejXx1u.tvE8msgFIpxqYAr.Cpy0tqggCaM/N6','Satpam Satu','satpam1','Security',NULL,NULL,'2025-01-01 08:00:00','2025-01-01 08:00:00'),
 (5,'u-5','$2a$04$xRz08yeJP4njX23zejXx1u.tvE8msgFIpxqYAr.Cpy0tqggCaM/N6','Tamu Aneh','tamu1','Tamu',NULL,NULL,'2025-01-01 08:00:00','2025-01-01 08:00:00');
INSERT INTO tbl_master_floor VALUES (1,'f-1','Lantai 1 Ruang UPS','UPS','2025-01-01','2025-01-01'),(2,'f-2','Lantai 2 DC','DC','2025-01-01','2025-01-01');
INSERT INTO tbl_master_visit_purpose VALUES (1,'p-1','Monitoring','2025-01-01','2025-01-01'),(22,'p-22','Lainnya','2025-01-01','2025-01-01');
INSERT INTO tbl_master_accompanying_staff VALUES (21,'s-21','Staf Satu','staf1','2025-01-01','2025-01-01'),(22,'s-22','Staf Dua','staf2','2025-01-01','2025-01-01');
INSERT INTO tbl_master_device_type VALUES (1,'dt-1','Laptop','2025-01-01','2025-01-01');
INSERT INTO tbl_master_device_brand VALUES (1,'db-1','Dell','2025-01-01','2025-01-01');
INSERT INTO tbl_visitor VALUES
 (1,'vu-1','KTP','3174012345670001','BUDI CONTOH',NULL,'PT.PNI','081234567890','budi@contoh.test','/api/images/visitor/vu-1/picture/face1.png','/api/images/visitor/vu-1/ktp/card1.png','2026-10-01 09:00:00','2026-10-01 09:00:00'),
 (2,'vu-2','KTP','3174 0123 4567 0001','BUDI C',NULL,'PNI','081200000002','budi2@contoh.test','/images/visitor/vu-2/picture/missing.png',NULL,'2026-10-10 09:00:00','2026-10-10 09:00:00'),
 (3,'vu-3','Others',NULL,'TANPA NOMOR',NULL,'CV Mitra Contoh','081200000003',NULL,NULL,NULL,'2026-10-02 09:00:00','2026-10-02 09:00:00'),
 (4,'3174099999990004','PASSPORT','x1234567','JOHN CONTOH',NULL,'PT PNI','081200000004','john@contoh.test','public_files/abc.png','http://example.invalid/x.png','2024-05-04 00:00:00','2024-05-04 00:00:00'),
 (5,'vu-5','NIP','12345','NIP PENDEK',NULL,'DJP','081200000005','nip@contoh.test',NULL,NULL,'2026-10-03 09:00:00','2026-10-03 09:00:00');
INSERT INTO tbl_visit_request (id,uuid,visitor_uuid,company,ticket_number,start_date,end_date,visit_purpose,floor,details,status,accompanying_staff,seksi_pkl,daftar_perangkat,created_at,updated_at) VALUES
 (1,'r-1','vu-1','PT.PNI','abCD12ef34','2026-10-20 00:00:00','2026-10-20 23:59:00','p-1','f-1','monitoring','Approved','s-21','M Yusuf Arief','[{"deviceType": "Laptop", "deviceBrand": "Dell", "devicePurpose": "Konfigurasi"}, {"deviceType": "", "deviceBrand": "", "devicePurpose": ""}]','2026-10-20 08:00:00','2026-10-20 08:01:00'),
 (2,'r-2','vu-2','PNI','TICKET0002','2026-10-21 09:00:00',NULL,'22','f-2','standby','Rejected',NULL,'Orang Tidak Dikenal',NULL,'2026-10-21 09:00:00','2026-10-21 09:00:00'),
 (3,'r-3','vu-3','CV Mitra Contoh','tk3','2026-10-22 09:00:00','2026-10-21 09:00:00','99','f-1','x','New',NULL,'Muhammad Naafi\' Contoh',NULL,'2026-10-22 09:00:00','2026-10-22 09:00:00'),
 (4,'r-4','no-such-visitor','X','TK4','2026-10-22 09:00:00','2026-10-22 09:00:00','p-1','f-1','x','Approved',NULL,NULL,NULL,'2026-10-22 09:00:00','2026-10-22 09:00:00');
INSERT INTO tbl_visitor_check VALUES
 (1,'c-1','vu-1','PT.PNI','abCD12ef34','p-1','s-21','2026-10-21 00:30:00','2026-10-21 08:00:00','2026-10-21 00:30:00','2026-10-21 08:00:00'),
 (2,'c-2','vu-2','PNI','TICKET0002','22','22','2026-10-21 09:00:00','2026-10-21 10:00:00','2026-10-21 09:00:00','2026-10-21 10:00:00'),
 (3,'4','3174012345670001',NULL,NULL,NULL,NULL,NULL,'2018-05-31 15:54:18',NULL,NULL),
 (4,'c-4','vu-1','PT.PNI','GHOST','p-1','s-21','2026-10-21 09:00:00',NULL,'2026-10-21 09:00:00','2026-10-21 09:00:00'),
 (5,'c-5','vu-1','PT.PNI','abCD12ef34','p-1','s-21',NULL,'2026-10-21 09:00:00','2026-10-21 09:00:00','2026-10-21 09:00:00'),
 (6,'c-6','vu-3','CV','tk3','99','-','2026-10-22 09:00:00',NULL,'2026-10-22 09:00:00','2026-10-22 09:00:00'),
 (7,'c-7','vu-3','CV','tk3','99','-','2026-10-22 13:00:00',NULL,'2026-10-22 13:00:00','2026-10-22 13:00:00'),
 (8,'c-8','vu-2','PNI','TICKET0002','22','s-22','2026-10-21 12:00:00','2026-10-21 11:00:00','2026-10-21 12:00:00','2026-10-21 12:00:00');
INSERT INTO tbl_user_log VALUES
 (1,'l-1','2026-10-20 08:01:00','pkl1','APPROVE','Visitor','Approve visit request BUDI CONTOH.','2026-10-20 08:01:00','2026-10-20 08:01:00'),
 (2,'l-2','2026-10-21 00:30:00','ghostuser','CHECK-IN','Visitor','Check-in visitor BUDI CONTOH.','2026-10-21 00:30:00','2026-10-21 00:30:00');
INSERT INTO tbl_visit_request (id,uuid,visitor_uuid,company,ticket_number,start_date,end_date,visit_purpose,floor,details,status,created_at,updated_at) VALUES
 (5,'r-5','VU-1 ','PNI','TK5','2026-10-23 09:00:00','2026-10-23 09:00:00','p-1','f-1','x','Approved','2026-10-23 09:00:00','2026-10-23 09:00:00');
INSERT INTO tbl_visitor VALUES
 (6,'vu-6','KTP','3174012345670001','ORANG LAIN SAMA NOMOR',NULL,'PT Lain','081200000006',NULL,NULL,NULL,'2026-09-01 09:00:00','2026-09-01 09:00:00');
INSERT INTO tbl_visit_request (id,uuid,visitor_uuid,company,ticket_number,start_date,end_date,visit_purpose,floor,details,status,created_at,updated_at) VALUES
 (6,'r-6','vu-6','PT Lain','TK6','2026-09-01 09:00:00','2026-09-01 09:00:00','p-1','f-1','x','Approved','2026-09-01 09:00:00','2026-09-01 09:00:00');
INSERT INTO tbl_visitor_check VALUES
 (9,'c-9','vu-1','PT.PNI','abCD12ef34','p-1','s-21','2026-10-20 10:00:00',NULL,'2026-10-20 10:00:00','2026-10-20 10:00:00'),
 (10,'c-10','x3174012345670001x','X',NULL,NULL,NULL,'2018-01-01 09:00:00',NULL,NULL,NULL);
