from app.audit.models import AuditEvent
from app.documents import storage
from app.visitors.models import VisitorDocument
from tests.conftest import auth_header, make_user, make_visitor


def doc(db, kind: str) -> VisitorDocument:
    v = make_visitor(db)
    d = VisitorDocument(
        visitor_id=v.id, document_type=kind, source="SCANNER", storage_key="x", sha256="0" * 64, mime="image/jpeg"
    )
    db.add(d)
    db.flush()
    d.storage_key = f"visitors/{v.id}/{kind.lower()}/{d.id}.jpg"
    storage.write(d.storage_key, b"\xff\xd8 synthetic")
    db.flush()
    return d


def test_list_visitor_documents(client, db):
    d = doc(db, "ID_CARD")
    r = client.get(f"/api/v1/visitors/{d.visitor_id}/documents", headers=auth_header(make_user(db, "SECURITY")))
    assert [(x["id"], x["kind"]) for x in r.json()] == [(d.id, "ID_CARD")]
    assert "storage_key" not in r.text


def test_id_image_requires_view_id_and_is_audited(client, db):
    d = doc(db, "ID_CARD")
    assert (
        client.get(f"/api/v1/documents/{d.id}/file", headers=auth_header(make_user(db, "SEKSI_PKL"))).status_code == 403
    )
    admin = make_user(db)
    r = client.get(f"/api/v1/documents/{d.id}/file", headers=auth_header(admin))
    assert r.status_code == 200 and r.content == b"\xff\xd8 synthetic"
    assert r.headers["cache-control"] == "no-store" and r.headers["content-type"] == "image/jpeg"
    assert (
        db.query(AuditEvent).filter_by(action="VIEW_ID_IMAGE", entity_id=d.visitor_id, actor_user_id=admin.id).count()
        == 1
    )


def test_face_photo_viewable_by_staff(client, db):
    d = doc(db, "FACE_PHOTO")
    assert (
        client.get(f"/api/v1/documents/{d.id}/file", headers=auth_header(make_user(db, "SECURITY"))).status_code == 200
    )
    assert client.get(f"/api/v1/documents/{d.id}/file").status_code == 401


def test_missing_document_404(client, db):
    assert client.get("/api/v1/documents/999999/file", headers=auth_header(make_user(db))).status_code == 404


def test_permission_checked_before_file_existence(client, db):
    d = doc(db, "ID_CARD")
    storage.delete(d.storage_key)
    r = client.get(f"/api/v1/documents/{d.id}/file", headers=auth_header(make_user(db, "SECURITY")))
    assert r.status_code == 403  # not 404: an unpermitted user learns nothing about the file
