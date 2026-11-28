# Kiosk PC: Debian / Ubuntu

One script, `install.sh`, sets up a kiosk PC:
- the **scanner agent** as a systemd service, started at boot;
- trust in the server's certificate;
- browser policies, so the camera and scanner work without prompts;
- the **kiosk launcher**: a desktop icon, also opened at login.

## 1. Requirements
- Ubuntu 22.04/24.04 or Debian 12 with a desktop (GNOME tested), and a user that logs in automatically.
  *Settings → Users → Automatic Login*.
- **Google Chrome** (recommended: `.deb` from google.com/chrome) or Chromium.
- The Plustek MobileOffice D600 Plus on USB, plus the camera.
- Network access to the server. Internet during the install (packages and `uv`), **or** the offline bundle
  (`deploy/OFFLINE.md`): with `offline/` next to `install.sh` it installs everything from there, on Ubuntu **24.04**.
- A kiosk token from the server: `.\vms.ps1 add-kiosk "Kiosk Lobi"`.

## 2. Install
Copy the repository to the kiosk (`git clone` or USB), log in as the kiosk user, then:
```bash
cd DJP-VMS/deploy/kiosk-linux
sudo ./install.sh
```
It asks for:

| Question | Answer |
|---|---|
| Server | Found automatically on the local network. Confirm, or type `https://10.10.1.20` |
| Kiosk token | The `kiosk_...` token from the server |

Without questions (for example over SSH):
`sudo ./install.sh --server https://10.10.1.20 --token kiosk_xxx --user kiosk --ca-sha256 <CA SHA-256>`.

It prints the server's **CA SHA-256** and asks you to confirm it matches the value the server installer printed.
Answer `n` if it differs: something else on the network answered. Pass `--ca-sha256 <value>` to check it
automatically. After that, every call to the server is verified, including the token check.

Then **reboot**. The kiosk opens full screen after login.

## 3. Daily use
- **Kiosk closed by accident:** double-click **DJP VMS Kiosk** on the desktop. It always opens a fresh full-screen
  kiosk, and replaces a window that is still open.
- **Leave kiosk mode (staff):** `Alt+F4`.
- The first time, GNOME may show the icon as untrusted: right-click → *Allow Launching*.

## 4. Change settings
Run `sudo ./install.sh` again. It keeps the previous answers. Pass `--server` or `--token` to change one of them.
The settings live in `/etc/vms-kiosk.conf`.

## 5. Scanner agent
| Task | Command |
|---|---|
| Status | `systemctl status vms-agent`, or `curl http://127.0.0.1:8765/status` |
| Restart | `sudo systemctl restart vms-agent` |
| Logs | `journalctl -u vms-agent -f` |

`/status` returns `connected`, `disconnected` (scanner off or unplugged), or `busy`.

The calibration in `agent/driver_linux/ops/` belongs to **one scanner unit**. When the scanner is replaced,
recalibrate it (`plustekDocumentScanner` project, `docs/LINUX.md` §6), copy the new `ops/` into `agent/driver_linux/`
and run `install.sh` again.

## 6. Troubleshooting
| Symptom | Check |
|---|---|
| "No VMS server answers" | Server running? `curl -k https://<server>/api/version` from the kiosk |
| "certificate does not cover" | Add the kiosk's server name/IP to `VMS_SITE_ADDRESS` (an IP also as `VMS_DEFAULT_SNI`) |
| Certificate warning in the kiosk | The kiosk's address for the server must be in `VMS_SITE_ADDRESS` on the server |
| Scanner "turn it on" | Hold the scanner button 3 s until green; `curl 127.0.0.1:8765/status` |
| Status `busy` without a scan | USB permission: unplug and replug the scanner once after install |
| Camera prompt or no camera | Browser policy: `chrome://policy` must list `VideoCaptureAllowedUrls` |
| Kiosk does not open at login | `~/.config/autostart/djp-vms-kiosk.desktop` exists; auto-login enabled |

## What is installed where
| Path | What |
|---|---|
| `/opt/vms/agent` | Scanner agent (runs as the `vms-agent` system user, group `scanner`) |
| `/opt/vms/python` | Python runtime for the agent, if the OS has none ≥ 3.12 |
| `/etc/systemd/system/vms-agent.service` | Agent service (starts at boot, restarts on failure) |
| `/etc/udev/rules.d/99-plustek-d600plus.rules` | USB access for group `scanner` |
| `/etc/vms-kiosk.conf` | Server address, kiosk token, browser |
| `/opt/vms/kiosk/open-kiosk.sh` | The launcher |
| `~/Desktop/` and `~/.config/autostart/djp-vms-kiosk.desktop` | Desktop icon and autostart |
| `/etc/opt/chrome/policies/managed/djp-vms-kiosk.json` | Chrome policy (same file for Chromium under `/etc/chromium*`) |
| `/usr/local/share/ca-certificates/djp-vms-root.crt` | The server's CA root (also in the user's NSS database) |

Uninstall: `sudo systemctl disable --now vms-agent`, then delete the paths above.
