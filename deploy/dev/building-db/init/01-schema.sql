CREATE DATABASE IF NOT EXISTS vms_kpdjpnew;
USE vms_kpdjpnew;

-- vms_kpdjpnew.sets_branch definition

CREATE TABLE `sets_branch` (
  `branch_ID` int(12) NOT NULL AUTO_INCREMENT,
  `branch_code` varchar(50) CHARACTER SET latin1 COLLATE latin1_general_ci NOT NULL,
  `branch_title` varchar(100) CHARACTER SET latin1 COLLATE latin1_general_ci NOT NULL,
  `branch_address` text CHARACTER SET latin1 COLLATE latin1_general_ci NOT NULL,
  `branch_desc` text NOT NULL,
  `branch_logo` text NOT NULL,
  `branch_input` int(20) NOT NULL,
  `branch_timing` timestamp NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  `branch_flag` int(1) NOT NULL,
  `branch_path` varchar(50) NOT NULL,
  PRIMARY KEY (`branch_ID`) USING BTREE
) ENGINE=InnoDB AUTO_INCREMENT=33 DEFAULT CHARSET=latin1 COLLATE=latin1_swedish_ci ROW_FORMAT=DYNAMIC COMMENT='//area module';


-- vms_kpdjpnew.sets_category definition

CREATE TABLE `sets_category` (
  `catID` int(12) NOT NULL AUTO_INCREMENT,
  `catBranch_code` varchar(20) NOT NULL COMMENT 'cabang category',
  `cat_title` varchar(100) NOT NULL,
  `cat_desc` text NOT NULL,
  `cat_icon` varchar(255) NOT NULL,
  `cat_input` int(11) NOT NULL,
  `cat_timing` timestamp NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  `cat_flag` int(1) NOT NULL COMMENT ' ',
  PRIMARY KEY (`catID`) USING BTREE
) ENGINE=InnoDB AUTO_INCREMENT=12 DEFAULT CHARSET=latin1 COLLATE=latin1_general_ci ROW_FORMAT=DYNAMIC;


-- vms_kpdjpnew.sets_floor definition

CREATE TABLE `sets_floor` (
  `floorID` int(12) NOT NULL AUTO_INCREMENT,
  `floor_areaID` varchar(10) NOT NULL,
  `floor_title` varchar(100) NOT NULL,
  `floor_desc` text NOT NULL,
  `floor_timing` timestamp NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  `floor_input` varchar(20) NOT NULL,
  `floor_flag` int(12) NOT NULL DEFAULT 0,
  PRIMARY KEY (`floorID`) USING BTREE
) ENGINE=InnoDB AUTO_INCREMENT=77 DEFAULT CHARSET=latin1 COLLATE=latin1_general_ci ROW_FORMAT=DYNAMIC;


-- vms_kpdjpnew.sets_groupaccess definition

CREATE TABLE `sets_groupaccess` (
  `group_ID` int(20) NOT NULL AUTO_INCREMENT,
  `group_title` varchar(100) NOT NULL,
  `group_desc` text NOT NULL,
  `group_flag` int(1) NOT NULL,
  `group_branch` varchar(50) DEFAULT NULL,
  PRIMARY KEY (`group_ID`) USING BTREE
) ENGINE=InnoDB AUTO_INCREMENT=10 DEFAULT CHARSET=latin1 COLLATE=latin1_swedish_ci ROW_FORMAT=DYNAMIC COMMENT='//LEVEL ACCESS USERS';


-- vms_kpdjpnew.sets_information definition

CREATE TABLE `sets_information` (
  `infoID` int(20) NOT NULL,
  `info_title` varchar(50) DEFAULT NULL,
  `info_about` text DEFAULT NULL,
  `info_visi` text DEFAULT NULL,
  `info_misi` text DEFAULT NULL,
  `info_logo` text DEFAULT NULL,
  `info_term` text DEFAULT NULL,
  `info_policy` text DEFAULT NULL,
  `info_input` varchar(50) DEFAULT NULL,
  `info_timing` datetime DEFAULT NULL,
  `info_flag` varchar(50) DEFAULT NULL,
  PRIMARY KEY (`infoID`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=latin1 COLLATE=latin1_general_ci ROW_FORMAT=DYNAMIC;


-- vms_kpdjpnew.sets_instansi definition

CREATE TABLE `sets_instansi` (
  `instansID` int(12) NOT NULL AUTO_INCREMENT COMMENT 'key',
  `instans_areaID` varchar(10) NOT NULL COMMENT 'area / branch table',
  `instans_floorID` varchar(10) NOT NULL COMMENT 'floor table',
  `instans_title` varchar(150) NOT NULL COMMENT 'title',
  `instans_desc` text NOT NULL,
  `instans_input` varchar(10) NOT NULL,
  `instans_timing` timestamp NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  `instans_flag` int(1) NOT NULL,
  PRIMARY KEY (`instansID`) USING BTREE
) ENGINE=InnoDB AUTO_INCREMENT=86 DEFAULT CHARSET=latin1 COLLATE=latin1_general_ci ROW_FORMAT=DYNAMIC;


-- vms_kpdjpnew.sets_menuaccess definition

CREATE TABLE `sets_menuaccess` (
  `no` int(10) NOT NULL AUTO_INCREMENT,
  `userid` int(6) NOT NULL,
  `menu_id` int(2) NOT NULL,
  `b_insert` int(1) NOT NULL,
  `b_edit` int(1) NOT NULL,
  `b_delete` int(1) NOT NULL,
  `b_print` int(1) NOT NULL,
  `b_approve` int(1) NOT NULL,
  `b_not_approve` int(1) NOT NULL,
  `status` int(1) NOT NULL,
  PRIMARY KEY (`no`) USING BTREE
) ENGINE=InnoDB AUTO_INCREMENT=314 DEFAULT CHARSET=latin1 COLLATE=latin1_swedish_ci ROW_FORMAT=DYNAMIC;


-- vms_kpdjpnew.sets_menus definition

CREATE TABLE `sets_menus` (
  `menuID` int(5) NOT NULL AUTO_INCREMENT,
  `menu_title` varchar(100) NOT NULL,
  `menu_type` varchar(20) NOT NULL,
  `menu_path` text NOT NULL,
  `menu_Url` text NOT NULL,
  `input_name` varchar(50) NOT NULL DEFAULT '0',
  `menu_short` varchar(20) NOT NULL,
  `menu_input` varchar(10) NOT NULL,
  `menu_flag` int(1) NOT NULL,
  PRIMARY KEY (`menuID`) USING BTREE
) ENGINE=InnoDB AUTO_INCREMENT=29 DEFAULT CHARSET=latin1 COLLATE=latin1_swedish_ci ROW_FORMAT=DYNAMIC;


-- vms_kpdjpnew.sets_socialmedia definition

CREATE TABLE `sets_socialmedia` (
  `socmedID` int(12) NOT NULL AUTO_INCREMENT,
  `socmed_title` varchar(20) NOT NULL,
  `socmed_icon` varchar(100) NOT NULL,
  `socmed_url` text NOT NULL,
  `socmed_input` varchar(50) NOT NULL,
  `socmed_timing` timestamp NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  `socmed_flag` int(1) NOT NULL,
  PRIMARY KEY (`socmedID`) USING BTREE
) ENGINE=InnoDB AUTO_INCREMENT=2 DEFAULT CHARSET=latin1 COLLATE=latin1_general_ci ROW_FORMAT=DYNAMIC;


-- vms_kpdjpnew.sets_transvisitor definition

CREATE TABLE `sets_transvisitor` (
  `visitorID` int(12) NOT NULL AUTO_INCREMENT,
  `visitor_code` varchar(20) NOT NULL,
  `visitor_numbadge` varchar(20) NOT NULL,
  `visitor_identitynumber` varchar(50) NOT NULL,
  `visitor_chipnumber` varchar(50) NOT NULL,
  `visitor_fullname` varchar(200) NOT NULL,
  `visitor_address` text NOT NULL,
  `visitor_country` varchar(100) NOT NULL,
  `visitor_phone` varchar(100) NOT NULL,
  `visitor_company` varchar(200) NOT NULL,
  `visitor_expirationdate` timestamp NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  `visitor_person` varchar(200) NOT NULL COMMENT 'Nama orang yang ditemui',
  `visitor_qty` varchar(30) NOT NULL COMMENT 'jumlah orang / visitor yang dibawa',
  `visitor_areaID` varchar(10) NOT NULL,
  `visitor_floorID` varchar(10) NOT NULL,
  `visitor_instancID` varchar(10) NOT NULL,
  `visitor_categorID` varchar(10) NOT NULL,
  `visitor_purposeID` varchar(10) NOT NULL,
  `visitor_placeDestination` varchar(100) NOT NULL,
  `visitor_remark` text NOT NULL,
  `visitor_remark_rcp` text NOT NULL COMMENT 'catatan resepsionist',
  `visitor_date` date NOT NULL,
  `visitor_imgktp` text NOT NULL,
  `visitor_imgreal` text NOT NULL,
  `visitor_checkIn` datetime NOT NULL,
  `visitor_checkOut` datetime NOT NULL,
  `visitor_timing` datetime NOT NULL,
  `visitor_input` varchar(20) NOT NULL,
  `visitor_flag` int(5) NOT NULL,
  `visitor_remarksfile` text NOT NULL,
  `visitor_no_dinas` varchar(100) NOT NULL DEFAULT '',
  `visitor_no_plat` varchar(50) NOT NULL DEFAULT '',
  PRIMARY KEY (`visitorID`) USING BTREE
) ENGINE=InnoDB AUTO_INCREMENT=53662 DEFAULT CHARSET=latin1 COLLATE=latin1_general_ci ROW_FORMAT=DYNAMIC;


-- vms_kpdjpnew.sets_users definition

CREATE TABLE `sets_users` (
  `usersID` int(20) NOT NULL AUTO_INCREMENT,
  `users_grpID` varchar(20) NOT NULL,
  `users_uname` varchar(100) NOT NULL,
  `users_upass` varchar(150) NOT NULL,
  `users_fullname` varchar(100) NOT NULL,
  `users_email` varchar(100) NOT NULL,
  `users_phone` varchar(20) NOT NULL,
  `users_forgot` varchar(255) DEFAULT NULL,
  `users_photos` text NOT NULL,
  `users_timing` datetime NOT NULL,
  `users_input` varchar(12) NOT NULL,
  `users_flag` int(1) NOT NULL,
  PRIMARY KEY (`usersID`) USING BTREE,
  KEY `users_groupID` (`users_grpID`) USING BTREE,
  KEY `users_groupID_2` (`users_grpID`) USING BTREE,
  KEY `users_grpID` (`users_grpID`) USING BTREE
) ENGINE=InnoDB AUTO_INCREMENT=6 DEFAULT CHARSET=latin1 COLLATE=latin1_swedish_ci ROW_FORMAT=DYNAMIC;


-- vms_kpdjpnew.sets_usersaccess definition

CREATE TABLE `sets_usersaccess` (
  `user_id` int(11) NOT NULL AUTO_INCREMENT,
  `group_id` int(11) DEFAULT NULL,
  `name` longtext DEFAULT NULL,
  `username` text DEFAULT NULL,
  `password` longtext DEFAULT NULL,
  `email` text DEFAULT NULL,
  `phone` longtext DEFAULT NULL,
  `address` longtext DEFAULT NULL,
  `Position` varchar(100) DEFAULT '0',
  `branch` int(11) DEFAULT NULL,
  `cookie` longtext DEFAULT NULL,
  `status` tinyint(4) DEFAULT 0 COMMENT '0, non aktif,1:aktif',
  `super` tinyint(4) DEFAULT 0,
  `last_login` datetime DEFAULT NULL,
  `added_by` int(11) DEFAULT NULL,
  `added_date` datetime DEFAULT NULL,
  `photos` text NOT NULL,
  `users_branch` varchar(50) CHARACTER SET latin1 COLLATE latin1_general_ci DEFAULT NULL,
  `users_pay` varchar(50) DEFAULT NULL,
  PRIMARY KEY (`user_id`) USING BTREE
) ENGINE=InnoDB AUTO_INCREMENT=101 DEFAULT CHARSET=latin1 COLLATE=latin1_swedish_ci ROW_FORMAT=DYNAMIC COMMENT='//login user app';


-- vms_kpdjpnew.sets_visitor_purpose definition

CREATE TABLE `sets_visitor_purpose` (
  `visitpurposeID` int(12) NOT NULL AUTO_INCREMENT,
  `visitpurpose_title` varchar(200) NOT NULL,
  `visitpurpose_desc` text NOT NULL,
  `visitpurpose_input` varchar(14) NOT NULL,
  `visitpurpose_timing` timestamp NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  `visitpurpose_flag` int(1) NOT NULL,
  PRIMARY KEY (`visitpurposeID`) USING BTREE
) ENGINE=InnoDB AUTO_INCREMENT=9 DEFAULT CHARSET=latin1 COLLATE=latin1_general_ci ROW_FORMAT=DYNAMIC;


-- vms_kpdjpnew.tabel_log definition

CREATE TABLE `tabel_log` (
  `log_id` int(11) NOT NULL AUTO_INCREMENT,
  `log_time` timestamp NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  `log_user` varchar(255) DEFAULT NULL,
  `log_tipe` int(11) DEFAULT NULL,
  `log_desc` varchar(255) DEFAULT NULL,
  PRIMARY KEY (`log_id`) USING BTREE
) ENGINE=InnoDB AUTO_INCREMENT=63796 DEFAULT CHARSET=latin1 COLLATE=latin1_swedish_ci ROW_FORMAT=DYNAMIC;