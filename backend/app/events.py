"""Live updates for the admin desk: Server-Sent Events fed by PostgreSQL NOTIFY (triggers in migration 0004).

Events carry only the changed table names, never data: the page reloads its lists through the normal API."""

import psycopg
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.auth.deps import Staff, current_staff
from app.core.config import get_settings
from app.core.db import get_db

router = APIRouter(tags=["events"])
CHANNEL = "vms_changes"
PING_S = 25  # a comment line this often keeps proxies from dropping the stream and notices a closed tab


@router.get("/events")
async def events(staff: Staff = Depends(current_staff), db: Session = Depends(get_db)) -> StreamingResponse:
    db.close()  # signed in; don't hold a pool connection for the life of the stream

    async def stream():
        url = get_settings().database_url.replace("+psycopg", "")
        async with await psycopg.AsyncConnection.connect(url, autocommit=True, connect_timeout=5) as conn:
            await conn.execute(f"LISTEN {CHANNEL}")
            yield "event: ready\ndata: \n\n"
            while True:
                tables = {n.payload async for n in conn.notifies(timeout=PING_S, stop_after=1)}
                yield f"data: {','.join(sorted(tables))}\n\n" if tables else ": ping\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})
