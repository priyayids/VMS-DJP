-- Runtime role: the API connects as vms_app; migrations run as the owner (vms).
CREATE ROLE vms_app LOGIN PASSWORD 'vms_app';
