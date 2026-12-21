"""Starts the scanner agent on a Windows kiosk (pythonw: no console window). Run by the 'DJP VMS - Scanner agent'
task at the kiosk user's logon; settings come from C:\\ProgramData\\DJP-VMS\\kiosk.json (deploy/kiosk-windows)."""

import json
import os
import sys
from pathlib import Path

conf_dir = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "DJP-VMS"
log_file = conf_dir / "agent.log"
if log_file.exists() and log_file.stat().st_size > 2_000_000:  # keep one older log at each start
    log_file.replace(log_file.with_suffix(".log.1"))
# pythonw has no console: stdout/stderr go to the log, or uvicorn's logging would fail on None.
sys.stdout = sys.stderr = open(log_file, "a", encoding="utf-8", buffering=1)  # noqa: SIM115
conf = json.loads((conf_dir / "kiosk.json").read_text())
os.environ.setdefault("VMS_AGENT_ALLOWED_ORIGINS", conf["origin"])
os.environ.setdefault("VMS_AGENT_WINDOWS_MODE", conf.get("scanner_mode") or "replay")
sys.path.insert(0, str(Path(__file__).resolve().parent))

import time  # noqa: E402
import traceback  # noqa: E402

from vms_agent.main import run  # noqa: E402

# Task Scheduler does not restart a process that exits, so the agent restarts itself (like systemd Restart=always).
while True:
    try:
        run()
    except Exception:
        traceback.print_exc()
    print("agent stopped; restarting in 5 s", flush=True)
    time.sleep(5)
