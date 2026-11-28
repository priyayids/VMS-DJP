-- The account the VMS connects with: SELECT only, as the real building server must give us.
CREATE USER 'vms_ro'@'%' IDENTIFIED BY 'vms_ro';
GRANT SELECT ON vms_kpdjpnew.* TO 'vms_ro'@'%';
