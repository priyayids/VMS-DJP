"""The legacy MySQL source: an existing server, or a throwaway mysql:5.7 container loaded from a dump."""

import secrets
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import Engine, create_engine, text

IMAGE = "mysql:5.7"  # the legacy server version; 8.x rejects parts of the dump


def _docker(*args: str, **kw) -> str:
    return subprocess.run(["docker", *args], check=True, capture_output=True, text=True, **kw).stdout.strip()


@contextmanager
def open_source(dump: Path | None = None, mysql_url: str | None = None) -> Iterator[Engine]:
    if mysql_url:
        engine = create_engine(mysql_url)
        try:
            yield engine
        finally:
            engine.dispose()
        return
    if dump is None:
        raise ValueError("give a dump file or a MySQL URL")

    name, password = f"vms-legacy-{secrets.token_hex(4)}", secrets.token_hex(12)
    # tmpfs: the loaded copy of the (real, personal) data lives in RAM only and vanishes with the container.
    _docker(
        "run",
        "-d",
        "--rm",
        "--name",
        name,
        "--tmpfs",
        "/var/lib/mysql",
        "-p",
        "127.0.0.1::3306",
        "-e",
        f"MYSQL_ROOT_PASSWORD={password}",
        "-e",
        "MYSQL_DATABASE=legacy",
        IMAGE,
    )
    try:
        for _ in range(90):
            ok = subprocess.run(
                ["docker", "exec", name, "mysql", "-uroot", f"-p{password}", "-e", "SELECT 1", "legacy"],
                capture_output=True,
            )
            if ok.returncode == 0:
                break
            time.sleep(1)
        else:
            raise RuntimeError("legacy MySQL did not start")
        with dump.open("rb") as f:
            subprocess.run(
                ["docker", "exec", "-i", name, "mysql", "-uroot", f"-p{password}", "legacy"],
                stdin=f,
                check=True,
                capture_output=True,
            )
        port = _docker("port", name, "3306/tcp").splitlines()[0].rsplit(":", 1)[1]
        engine = create_engine(f"mysql+pymysql://root:{password}@127.0.0.1:{port}/legacy?charset=utf8mb4")
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
        try:
            yield engine
        finally:
            engine.dispose()
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
