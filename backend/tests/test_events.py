import psycopg

from tests.conftest import OWNER, TEST_DB, auth_header, make_user


def test_a_write_to_visits_notifies_listeners_on_commit():
    # Own autocommit connections: the usual rolled-back test transaction never commits, so it never notifies.
    url = f"{OWNER}/{TEST_DB}".replace("+psycopg", "")
    with psycopg.connect(url, autocommit=True) as listener, psycopg.connect(url, autocommit=True) as writer:
        listener.execute("LISTEN vms_changes")
        writer.execute("UPDATE visit_request SET status = status WHERE false")  # statement-level: fires on 0 rows
        writer.execute("UPDATE attendance SET id = id WHERE false")
        got = [n.payload for n in listener.notifies(timeout=2, stop_after=2)]
    assert got == ["visit_request", "attendance"]


def test_events_need_a_signed_in_user(client):
    assert client.get("/api/v1/events").status_code == 401


def test_events_stream_opens_with_ready(client, db):
    with client.stream("GET", "/api/v1/events", headers=auth_header(make_user(db))) as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        assert next(r.iter_lines()) == "event: ready"
