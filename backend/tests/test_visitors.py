from app.audit.models import AuditEvent
from app.visitors.models import Company
from app.visitors.router import resolve_company
from tests.conftest import auth_header, make_user, make_visit, make_visitor, with_type_id

NIK = "3174012345670001"


def visitor_with_nik(db, nik=NIK, **kw):
    v = make_visitor(db, **kw)
    v.id_number = nik
    db.flush()
    return v


def test_list_masks_id_numbers(client, db):
    visitor_with_nik(db)
    r = client.get("/api/v1/visitors", headers=auth_header(make_user(db, "SECURITY")))
    assert r.status_code == 200 and NIK not in r.text and "3174 •••• 0001" in r.text


def test_search_by_exact_nik_and_by_name(client, db):
    v = visitor_with_nik(db, company_id=resolve_company(db, "PT Contoh Sejahtera").id)
    v.name = "BUDI SANTOSO"
    visitor_with_nik(db, "3174012345670002")
    db.flush()
    h = auth_header(make_user(db))
    by_nik = client.get("/api/v1/visitors", params={"q": "3174 0123 4567 0001"}, headers=h).json()
    assert [x["id"] for x in by_nik["items"]] == [v.id]
    by_name = client.get("/api/v1/visitors", params={"q": "budi"}, headers=h).json()
    assert v.id in [x["id"] for x in by_name["items"]]
    by_company = client.get("/api/v1/visitors", params={"q": "contoh"}, headers=h).json()
    assert v.id in [x["id"] for x in by_company["items"]]


def test_detail_includes_visits_and_counts(client, db):
    v = visitor_with_nik(db)
    make_visit(db, visitor_id=v.id, ticket_code="AAAA2222")
    body = client.get(f"/api/v1/visitors/{v.id}", headers=auth_header(make_user(db))).json()
    assert body["visit_count"] == 1 and body["visits"][0]["ticket_code"] == "AAAA2222"
    assert NIK not in str(body)


def test_reveal_requires_view_id_and_is_audited(client, db):
    v = visitor_with_nik(db)
    assert (
        client.get(f"/api/v1/visitors/{v.id}/id-number", headers=auth_header(make_user(db, "SEKSI_PKL"))).status_code
        == 403
    )
    admin = make_user(db)
    r = client.get(f"/api/v1/visitors/{v.id}/id-number", headers=auth_header(admin))
    assert r.json() == {"id_number": NIK}
    assert (
        db.query(AuditEvent)
        .filter_by(action="VIEW_ID", entity_type="visitor", entity_id=v.id, actor_user_id=admin.id)
        .count()
        == 1
    )


def edit_body(**kw):
    body = {
        "name": "BUDI SANTOSO",
        "phone": "081234567890",
        "email": "budi@contoh.co.id",
        "company_name": "PT Contoh",
        "id_type": "KTP",
        "id_number": NIK,
    }
    return with_type_id(body | kw)


def test_edit_audit_has_field_names_not_values(client, db):
    v = visitor_with_nik(db)
    r = client.put(
        f"/api/v1/visitors/{v.id}",
        headers=auth_header(make_user(db, "SEKSI_PKL")),
        json=edit_body(phone="0811 1111 2222"),
    )
    assert r.status_code == 200 and r.json()["phone"] == "081111112222"
    e = db.query(AuditEvent).filter_by(action="UPDATE", entity_type="visitor", entity_id=v.id).one()
    assert "phone" in e.detail["changed"] and "081111112222" not in str(e.detail)


def test_edit_requires_visitor_edit(client, db):
    v = visitor_with_nik(db)
    assert (
        client.put(
            f"/api/v1/visitors/{v.id}", headers=auth_header(make_user(db, "SECURITY")), json=edit_body()
        ).status_code
        == 403
    )


def test_edit_validates_id_number(client, db):
    v = visitor_with_nik(db)
    r = client.put(f"/api/v1/visitors/{v.id}", headers=auth_header(make_user(db)), json=edit_body(id_number="123"))
    assert r.status_code == 422


def test_edit_duplicate_id_409(client, db):
    visitor_with_nik(db)
    other = visitor_with_nik(db, "3174012345670002")
    r = client.put(f"/api/v1/visitors/{other.id}", headers=auth_header(make_user(db)), json=edit_body())
    assert (r.status_code, r.json()["detail"]) == (409, "visitor_exists")


def test_resolve_company_reuses_normalized(db):
    a = resolve_company(db, "PT. PNI")
    b = resolve_company(db, "pni")
    assert a.id == b.id and a.name == "PT. PNI"
    assert db.query(Company).filter_by(normalized_name="PNI").count() == 1


def test_edit_without_id_fields_keeps_the_number(client, db):
    """Seksi PERKASA may edit contact data without the right to see the full NIK."""
    v = visitor_with_nik(db)
    body = edit_body(phone="0811 2222 3333")
    del body["id_type_id"], body["id_number"]
    r = client.put(f"/api/v1/visitors/{v.id}", headers=auth_header(make_user(db, "SEKSI_PKL")), json=body)
    assert r.status_code == 200
    db.refresh(v)
    assert (v.id_type, v.id_number, v.phone) == ("KTP", NIK, "081122223333")


def test_review_names_the_field_and_the_expected_format(client, db):
    nip_as_ktp = visitor_with_nik(db, nik="198501012010011001", needs_review=True)
    empty = make_visitor(db, needs_review=True)
    empty.id_number = None
    renamed = visitor_with_nik(db, nik="3174012345670009", needs_review=True)  # valid number: a name question
    db.flush()
    h = auth_header(make_user(db, "SECURITY"))
    get = lambda v: client.get(f"/api/v1/visitors/{v.id}", headers=h).json()["review"]  # noqa: E731
    assert get(nip_as_ktp) == {
        "field": "id_number",
        "problem": "Tercatat sebagai KTP, tetapi nomornya 18 digit: kemungkinan ini NIP pegawai, bukan NIK.",
        "expected": "NIK 16 digit angka",
    }
    assert get(empty)["field"] == "id_number" and "kosong" in get(empty)["problem"]
    assert get(renamed)["field"] == "name" and get(renamed)["expected"] is None


def test_edit_clears_review_only_when_the_number_is_valid(client, db):
    bad = visitor_with_nik(db, nik="12345", needs_review=True)
    h = auth_header(make_user(db, "SEKSI_PKL"))
    contact_only = edit_body()
    del contact_only["id_type_id"], contact_only["id_number"]
    assert client.put(f"/api/v1/visitors/{bad.id}", headers=h, json=contact_only).json()["needs_review"] is True
    fixed = client.put(f"/api/v1/visitors/{bad.id}", headers=h, json=edit_body()).json()
    assert fixed["needs_review"] is False and fixed["review"] is None


def test_edit_allows_blank_contact_and_company(client, db):
    """Records imported from the old system often lack phone, email and company; staff must still fix them."""
    v = visitor_with_nik(db, nik="198507122010011003")
    v.needs_review = True
    db.flush()
    r = client.put(
        f"/api/v1/visitors/{v.id}",
        headers=auth_header(make_user(db, "SEKSI_PKL")),
        json=edit_body(phone="", email=" ", company_name="", id_number="3175046512850007"),
    )
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["phone"] is None and out["email"] is None and out["company"] is None
    assert out["needs_review"] is False


def test_edit_still_rejects_a_bad_phone(client, db):
    v = visitor_with_nik(db)
    r = client.put(
        f"/api/v1/visitors/{v.id}", headers=auth_header(make_user(db, "SEKSI_PKL")), json=edit_body(phone="12ab")
    )
    assert r.status_code == 422
