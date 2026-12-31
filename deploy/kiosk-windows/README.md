# Kiosk PC: Windows 10/11 (offline)

`install.cmd` sets up a Windows kiosk from the offline bundle (`deploy/OFFLINE.md`):
- **Python 3.12** under `C:\VMS\python` and the **scanner agent** under `C:\VMS\agent`, started at the kiosk user's
  logon (task *DJP VMS - Scanner agent*);
- the **Plustek D600 Plus driver** (you click through its installer and calibration);
- trust in the server's certificate (fingerprint checked);
- Edge/Chrome policies, so the camera and scanner work without prompts;
- the **kiosk launcher** (*DJP VMS Kiosk* on the Public desktop and in the shared Startup folder, so it opens at
  logon), full screen in Edge, or Chrome if installed;
- `C:\Users\Public\Documents\ScanDoc` limited to the kiosk user and administrators (scans are personal data).

The agent restarts itself if it stops (5 s).

The Linux kiosk (`deploy/kiosk-linux/`) stays the reference: there the agent drives the scanner itself. The Windows
agent was written without a scanner at hand, from `plustekDocumentScanner/docs/WINDOWS.md`: **test it on the real
unit before go-live** (§5).

## 1. Requirements
- Windows 10/11, a local user that logs in automatically (`netplwiz`) and the bundle on the PC or a USB disk.
- The Plustek MobileOffice D600 Plus on USB, its calibration sheet (in the box), and the camera.
- A kiosk token from the server: `.\vms.ps1 add-kiosk "Kiosk Lobi"`, and the server's **CA SHA-256**.

## 2. Install
Right-click `deploy\kiosk-windows\install.cmd` → **Run as administrator**. It asks for:

| Question | Answer |
|---|---|
| Windows user | The kiosk's auto-logon user |
| Plustek driver | Scanner **on** first (hold the button 3 s, light green). English → Next → keep all four features (Driver, DocAction, DocTWAIN, WIA) → Install → calibration with the striped sheet face up → last page: pick **No, I will restart my computer later** (Yes is preselected) → Finish |
| Server address | e.g. `https://10.10.1.20` |
| CA SHA-256 | Compare with the value the server installer printed |
| Kiosk token | The `kiosk_...` token |

Without questions: `install.ps1 -Server https://10.10.1.20 -Token kiosk_xxx -User kiosk -CaSha256 <value>`.
Re-running is safe: it keeps the answers and updates the agent.

## 3. How the scanner is driven
The agent (`agent/vms_agent/driver_windows.py`) has two ways; `install.ps1 -ScannerMode auto|wia|button` picks one
(default `auto`, kept in `C:\ProgramData\DJP-VMS\kiosk.json`):

| Mode | How | Kiosk tells the visitor |
|---|---|---|
| `wia` | The agent starts a duplex scan over WIA (official driver): same flow as Linux, the card is pulled in | "Push gently until the card is pulled in" |
| `button` | The visitor presses the scanner's button; DocAction saves `ScanDoc\<time>-01.jpg` / `-02.jpg`; the agent takes the pair and deletes it | "...then press the button on the scanner" |
| `auto` | WIA while it works; after an unexpected WIA error it switches to the button until the agent restarts | follows the agent (`/status` → `mode`) |

## 4. Button fallback: configure DocAction once
Only needed when WIA does not work on the unit. Start menu → `docaction` → **Button Configuration**
(WINDOWS.md §4): Scan Type **Sheet Feeder (Duplex)**, Mode **Color**, Resolution **300**, File Format **JPEG**,
folder `C:\Users\Public\Documents\ScanDoc` (default), and **no application** to open the scan (or the kiosk loses
focus). To always use the button: run `install.ps1 -ScannerMode button` again, then log the kiosk user off and on.

## 5. First test on the real unit (before go-live)
1. `http://127.0.0.1:8765/status` in a browser: `"state": "connected"`, and `"mode": "auto"` (WIA works) or
   `"button"`.
2. Kiosk → KTP → insert a card. **WIA:** the card is pulled in and both faces fill the form. **Button:** press the
   scanner's button.
3. If WIA fails, `C:\ProgramData\DJP-VMS\agent.log` shows the error. Note it for the developers (WIA property or error
   code), set the button fallback (§4) meanwhile.
4. Check `C:\Users\Public\Documents\ScanDoc` stays empty after scans (personal data is deleted after each scan).

## 6. Troubleshooting
| Symptom | Check |
|---|---|
| Kiosk says the scanner service is not running | Task Scheduler → *DJP VMS - Scanner agent* → Run; log `C:\ProgramData\DJP-VMS\agent.log` |
| "Scanner is off" | Hold the scanner button 3 s until green; Device Manager lists it under *Imaging devices* |
| "Confirm Uninstall" when starting the Plustek setup by hand | The driver is already installed: Cancel. `install.cmd` skips it by itself |
| Camera prompt | `edge://policy` must list `VideoCaptureAllowedUrls` with the server |
| Certificate warning | Run the installer again (it re-imports the CA); the server name/IP must be in `VMS_SITE_ADDRESS` |
| Stripes or colour cast in scans | Clean the slot, run the Plustek **Calibration Wizard** again |

## Reach the server by name (`vms-djp`)
1. Server: put `vms-djp` first in `VMS_SITE_ADDRESS` in `.env` (e.g. `vms-djp, 10.10.1.20`; new installs offer it),
   then `.\vms.ps1 restart`. Caddy adds the name to its certificate from the local CA the kiosks already trust.
2. Each kiosk, administrator PowerShell in this folder: `.\set-hostname.ps1 -ServerIp 10.10.1.20`. It writes
   `10.10.1.20 vms-djp` to the hosts file, checks `https://vms-djp` answers, and points the kiosk browser and the
   scanner agent at it. Sign the kiosk user out and in again.
