import base64
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from vms_agent import __version__
from vms_agent.driver import CANCELLED, LinuxReplayDriver, ScanDriver, ScanError

REASONS = {
    2: (503, "scanner_off"),
    3: (408, "no_card"),
    4: (409, "busy"),
    5: (502, "scan_failed"),
    CANCELLED: (499, "cancelled"),
}


WIN_SCAN = Path(__file__).resolve().parent / "win_scan.py"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VMS_AGENT_")
    allowed_origins: str = "https://localhost"  # comma list: the kiosk site(s) allowed to call this agent
    port: int = 8765
    script: Path = Path(__file__).resolve().parents[1] / "driver_linux" / "scan.py"
    python: str | None = None
    # Windows only: replay = the Linux replay driver through UsbDk (win_scan.py: card pulled in, scanned, returned
    # out the front); wia = the agent starts a WIA scan (card leaves out the back), button = the visitor presses the
    # scanner's button (DocAction), auto = WIA, falling back to the button after a WIA failure (driver_windows.py).
    windows_mode: Literal["replay", "wia", "button", "auto"] = "auto"
    scandoc: Path = Path(r"C:\Users\Public\Documents\ScanDoc")


class ScanIn(BaseModel):
    timeout: int = Field(60, ge=1, le=600)


def create_app(
    driver: ScanDriver, allowed_origins: list[str], allowed_hosts: tuple[str, ...] = ("127.0.0.1", "localhost")
) -> FastAPI:
    app = FastAPI(title="VMS scanner agent", docs_url=None, redoc_url=None, openapi_url=None)
    # DNS rebinding: a hostile page whose name resolves to 127.0.0.1 would otherwise count as same-origin.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(allowed_hosts))
    app.add_middleware(
        CORSMiddleware, allow_origins=allowed_origins, allow_methods=["GET", "POST"], allow_headers=["content-type"]
    )

    @app.middleware("http")
    async def private_network(request: Request, call_next):
        # Chrome asks before a public/HTTPS page may call 127.0.0.1; answer yes only for the kiosk's own site.
        response = await call_next(request)
        if (
            request.headers.get("access-control-request-private-network") == "true"
            and request.headers.get("origin") in allowed_origins
        ):
            response.headers["Access-Control-Allow-Private-Network"] = "true"
        return response

    @app.get("/status")
    def status() -> dict:
        # mode "button": the visitor must press the scanner's button (Windows fallback); "auto": the card is pulled in
        mode = getattr(driver, "active_mode", lambda: "auto")()
        return {"state": driver.status(), "version": __version__, "mode": "button" if mode == "button" else "auto"}

    @app.post("/scan")
    def scan(body: ScanIn) -> dict:  # sync: runs in the threadpool, so /cancel stays responsive
        try:
            faces = driver.scan(body.timeout)
        except ScanError as e:
            status_code, reason = REASONS.get(e.code, (502, "scan_failed"))
            raise HTTPException(status_code, {"code": e.code, "reason": reason}) from None
        return {"faces": [base64.b64encode(f).decode() for f in faces]}

    @app.post("/cancel", status_code=204)
    def cancel() -> Response:
        driver.cancel()
        return Response(status_code=204)

    return app


def run() -> None:
    import sys

    import uvicorn

    s = Settings()
    if sys.platform == "win32" and s.windows_mode == "replay":
        driver: ScanDriver = LinuxReplayDriver(WIN_SCAN, s.python or sys.executable)
    elif sys.platform == "win32":
        from vms_agent.driver_windows import WindowsDriver

        driver = WindowsDriver(s.windows_mode, s.scandoc)
    else:
        driver = LinuxReplayDriver(s.script, s.python or sys.executable)
    origins = [o.strip() for o in s.allowed_origins.split(",") if o.strip()]
    # No access log: the scan screen polls /status every 2 s, which filled agent.log between agent restarts. Localhost
    # only, by design.
    uvicorn.run(create_app(driver, origins), host="127.0.0.1", port=s.port, access_log=False)
