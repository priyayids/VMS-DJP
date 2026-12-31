Kartu Visitor error 2013 after the IP change: on the VMS server double-click fix-building-hosts.cmd, click Yes,
type the building server's root password once. It ends with the Kartu Visitor check (OK Database).

If it says there is no SSH or ssh.exe is missing, do the same at the building server's console, as root:
  cp -n /etc/hosts /etc/hosts.bak-vms-ip
  echo '10.247.251.7 djp-vms-server-new' >> /etc/hosts
  mysqladmin flush-hosts
