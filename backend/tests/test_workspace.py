from datetime import UTC, datetime, timedelta
from io import BytesIO
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from backend.main import app
from backend.tests.test_application import BASE, isolated, make_report
from scripts.review_doctor import review


def create_account(client, role):
    email = f"{uuid4().hex}@example.test"
    password = "fictional workspace account"
    response = client.post("/api/register", json={"role": role, "name": f"Fictional {role}",
                                                   "email": email, "password": password})
    assert response.status_code == 201, response.text
    return email, password


def ok(response, status=200):
    assert response.status_code == status, response.text[:400]
    return response.json() if response.content else None


C = {"confirmed": True}
PROFILE = {
    "qualification": "Fictional qualification", "specialty": "Fictional general practice",
    "registration": "DEMO-REVIEW-1", "authority": "Fictional issuing office",
    "affiliation": "Fictional clinic", "preferences": "In person",
}


def test_connected_workflow_with_revocation_and_restart(isolated):
    with TestClient(app, base_url=BASE) as patient, TestClient(app, base_url=BASE) as doctor, TestClient(app, base_url=BASE) as outsider:
        patient_email, patient_password = create_account(patient, "patient")
        doctor_email, _ = create_account(doctor, "doctor")
        create_account(outsider, "doctor")
        self_id = ok(patient.get("/api/workspace"))["profiles"][0]["id"]
        ok(patient.put("/api/consent/records", json={"granted": True}), 204)
        saved = ok(doctor.put("/api/workspace/professional", json=PROFILE))
        doctor_id = saved["doctor"]
        assert saved["status"] == "pending"
        assert doctor_id not in [row["id"] for row in ok(patient.get("/api/workspace/doctors"))]
        try:
            review(doctor_email, saved["revision"] + 1, "verified", "Fictional test reference")
        except ValueError:
            pass
        else:
            raise AssertionError("A stale credential revision was accepted.")
        review(doctor_email, saved["revision"], "verified", "Fictional test reference")
        assert doctor_id in [row["id"] for row in ok(patient.get("/api/workspace/doctors"))]
        profile_path = f"/api/workspace/profiles/{self_id}"
        ok(patient.post(profile_path + "/records/history", json={"title": "Fictional chart observation", "note": "Sample history"}), 201)
        intake = ok(patient.post(profile_path + "/intake", json={
            "description": "I cannot breathe", "duration": "Now", "severity": 9,
        }), 201)
        assert intake["urgent"] and "112" in intake["message"]
        support = ok(patient.post(profile_path + "/intake/" + intake["id"] + "/support"))
        assert support["origin"] == "emergency_rule" and not support["questions"]
        nonurgent = ok(patient.post(profile_path + "/intake", json={
            "description": "Fictional symptom log entry", "duration": "Two days", "severity": 3,
        }), 201)
        support = ok(patient.post(profile_path + "/intake/" + nonurgent["id"] + "/support"))
        assert len(support["questions"]) == 3 and support["origin"] == "standard_questions"
        path = isolated / "lab.png"
        make_report(path)
        attachment = ok(patient.post("/api/reports", files={"file": ("lab.png", path.read_bytes(), "image/png")}), 201)
        ok(patient.put("/api/reports/" + attachment["id"], json={"confirmed": True}), 200)

        request = {"doctor": doctor_id, "profile": self_id, "reason": "Fictional care request",
                   "scopes": ["history", "reports", "intake"]}
        assert patient.post("/api/care", json={**request, "confirmed": False}).status_code == 422
        key = ok(patient.post("/api/care", json={**C, **request}), 201)["id"]
        root = f"/api/care/{key}"
        assert doctor.get(root + "/chart").status_code == 403
        assert outsider.get(root + "/chart").status_code == 404
        ok(doctor.put(root + "/association/accepted", json=C), 204)
        chart = ok(doctor.get(root + "/chart"))["chart"]
        assert set(chart) == {"history", "year_of_birth", "allergies", "reports", "intake"}
        assert chart["reports"][0]["id"] == attachment["id"]
        assert doctor.get(root + "/reports/" + attachment["id"] + "/original").content == path.read_bytes()

        start = datetime.now(UTC) + timedelta(days=2)
        slot_ids = []
        for offset in (0, 2, 4):
            begin = start + timedelta(hours=offset)
            slot_ids.append(ok(doctor.post("/api/care/calendar/availability", json={
                "starts": begin.isoformat(), "ends": (begin + timedelta(minutes=30)).isoformat(), "mode": "phone",
            }), 201)["id"])
        visit = ok(patient.post("/api/care/calendar/bookings", json={**C, "care": key, "slot": slot_ids[0]}), 201)["id"]
        assert patient.post("/api/care/calendar/bookings", json={**C, "care": key, "slot": slot_ids[0]}).status_code == 409
        ok(doctor.put(f"/api/care/calendar/bookings/{visit}/move", json={**C, "slot": slot_ids[1]}), 204)
        assert ok(patient.get("/api/workspace"))["visits"][0]["slot"] == slot_ids[1]
        ok(patient.put(f"/api/care/calendar/bookings/{visit}/cancelled", json=C), 204)
        assert ok(doctor.get("/api/workspace"))["visits"][0]["status"] == "cancelled"
        active_visit = ok(patient.post("/api/care/calendar/bookings", json={**C, "care": key, "slot": slot_ids[2]}), 201)["id"]

        summary = ok(doctor.post(root + "/summarize"), 201)
        item = summary["id"]
        clinical = f"/api/care/clinical/{item}"
        assert ok(patient.get(root + "/drafts")) == []
        rejected = ok(doctor.post(root + "/drafts", json={"kind": "summary", "body": "Rejected sample content"}), 201)["id"]
        rejection = f"/api/care/clinical/{rejected}/review"
        before = ok(patient.get("/api/workspace/notifications"))
        assert doctor.put(rejection, json={**C, "revision": 1, "state": "rejected"}).status_code == 422
        ok(doctor.put(rejection, json={**C, "revision": 1, "state": "rejected", "note": "Incomplete sample"}), 204)
        assert ok(patient.get(root + "/drafts")) == []
        assert ok(patient.get("/api/workspace/notifications")) == before
        assert doctor.put(rejection, json={**C, "revision": 1, "state": "approved"}).status_code == 409
        assert outsider.put(clinical + "/review", json={**C, "revision": 1, "state": "approved"}).status_code == 404
        ok(doctor.put(clinical + "/review", json={**C, "revision": 1, "state": "clarification", "note": "Check the sample"}), 204)
        assert ok(patient.get(root + "/drafts")) == []
        due = datetime.now(UTC) + timedelta(days=3)
        ok(doctor.put(clinical, json={"revision": 1, "kind": "followup", "body": "Fictional follow-up review",
                                     "due": due.isoformat()}), 204)
        assert doctor.put(clinical + "/review", json={**C, "revision": 1, "state": "approved"}).status_code == 409
        assert doctor.put(clinical + "/review", json={"confirmed": False, "revision": 2, "state": "approved"}).status_code == 422
        ok(doctor.put(clinical + "/review", json={**C, "revision": 2, "state": "approved"}), 204)
        assert ok(patient.get(root + "/drafts"))[0]["body"] == "Fictional follow-up review"
        ok(patient.put(clinical + "/acknowledge", json=C), 204)
        assert ok(patient.get(profile_path + "/reminders"))[0]["due"] == int(due.timestamp())
        assert ok(doctor.get("/api/workspace/notifications"))
        ok(patient.put(root + "/sharing", json={**C, "scopes": ["history"]}), 204)
        assert doctor.get(root + "/reports/" + attachment["id"]).status_code == 403
        assert ok(doctor.get(root + "/drafts")) == []
        ok(patient.put(root + "/association/revoked", json=C), 204)
        assert doctor.get(root + "/chart").status_code == 403
        assert next(item for item in ok(patient.get("/api/workspace"))["visits"] if item["id"] == active_visit)["status"] == "cancelled"
    with TestClient(app, base_url=BASE) as restored:
        ok(restored.post("/api/login", json={"email": patient_email, "password": patient_password}), 204)
        assert ok(restored.get(root + "/drafts"))[0]["acknowledgement"]
        assert next(item for item in ok(restored.get("/api/workspace"))["visits"] if item["id"] == visit)["status"] == "cancelled"


def test_family_scope_and_guest_upload_lifecycle(isolated):
    with TestClient(app, base_url=BASE) as owner, TestClient(app, base_url=BASE) as caregiver, TestClient(app, base_url=BASE) as guest1, TestClient(app, base_url=BASE) as guest2:
        create_account(owner, "patient")
        caregiver_email, _ = create_account(caregiver, "patient")
        ok(owner.put("/api/consent/records", json={"granted": True}), 204)
        self_id = ok(owner.get("/api/workspace"))["profiles"][0]["id"]
        family = ok(owner.post("/api/workspace/profiles", json={"name": "Fictional relative", "relationship": "parent"}), 201)["id"]
        base = f"/api/workspace/profiles/{family}"
        ok(owner.post(base + "/records/medication", json={"title": "Fictional family medication"}), 201)
        assert caregiver.get(base).status_code == 404
        grant = {**C, "email": caregiver_email, "permission": "read"}
        ok(owner.put(base + "/caregiver", json=grant), 204)
        assert ok(caregiver.get(base))["chart"]["medication"][0]["title"] == "Fictional family medication"
        assert caregiver.get("/api/workspace/profiles/" + self_id).status_code == 404
        assert caregiver.post(base + "/records/history", json={"title": "Not a write grant"}).status_code == 404
        ok(owner.put(base + "/caregiver", json={**grant, "permission": "manage"}), 204)
        ok(caregiver.post(base + "/tracking", json={
            "kind": "weight", "value": "70.1", "unit": "kg", "observed": datetime.now(UTC).isoformat(),
        }), 201)
        assert ok(owner.get(base))["chart"]["tracking"][0]["value"] == "70.1"
        ok(owner.put("/api/consent/records", json={"granted": False}), 204)
        ok(owner.put("/api/consent/records", json={"granted": True}), 204)
        assert caregiver.get(base).status_code == 404

        path = isolated / "temporary.png"
        make_report(path)
        for guest in (guest1, guest2):
            ok(guest.post("/api/guest"), 204)
        upload = ok(guest1.post("/api/reports", files={"file": ("temporary.png", path.read_bytes(), "image/png")}), 201)
        assert upload["temporary"] and upload["expires"]
        report = "/api/reports/" + upload["id"]
        assert guest2.get(report).status_code == 404
        assert guest2.get(report + "/original").status_code == 404
        response = ok(guest1.post("/api/conversations/message", json={"text": "Explain my report", "mode": "records"}))
        assert response["assistant"]["local"][0]["items"]
        create_account(guest1, "patient")
        assert guest1.get(report).status_code in (403, 404)
        assert owner.get(report + "/original").status_code == 404


def test_mixed_multipage_report_preserves_source_and_literal_corrections(isolated):
    path = isolated / "fictional-scan.png"
    make_report(path)
    scanned = BytesIO()
    with Image.open(path) as image:
        image.convert("RGB").save(scanned, format="PDF")
    scanned.seek(0)
    writer = PdfWriter()
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                             NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    for number in range(5):
        page = writer.add_blank_page(width=612, height=792)
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
        })
        stream = DecodedStreamObject()
        stream.set_data(
            b"BT /F1 14 Tf 50 700 Td (Date: 12 January 2026) Tj 0 -32 Td "
            b"(Medicine: Fictional tablet; Strength: Unreadable) Tj ET"
            if not number else b"BT /F1 12 Tf 50 700 Td (Fictional report attachment) Tj ET"
        )
        page[NameObject("/Contents")] = writer._add_object(stream)
    writer.append(scanned)
    pdf = BytesIO()
    writer.write(pdf)
    with TestClient(app, base_url=BASE) as user:
        create_account(user, "patient")
        ok(user.put("/api/consent/records", json={"granted": True}), 204)
        uploaded = ok(user.post("/api/reports", files={"file": ("mixed.pdf", pdf.getvalue(), "application/pdf")}), 201)
        assert len(uploaded["pages"]) == 6
        assert uploaded["pages"][0]["method"] == "embedded_pdf_text"
        scanned_page = uploaded["pages"][5]
        assert scanned_page["method"] in {"tesseract_ocr", "paddle_ocr"}
        assert scanned_page["coordinate_space"] == "rendered_page_pixels"
        assert any("93" in line["text"] for line in scanned_page["lines"])
        assert uploaded["prescription_entries"][0]["medicine"]["text"] == "Fictional tablet"
        assert uploaded["prescription_entries"][0]["strength"]["text"] == "Unreadable"
        basename = "/api/reports/" + uploaded["id"]
        assert user.get(basename + "/original").content == pdf.getvalue()
        reviewed = ok(user.put(basename, json={**C, "corrections": {"date.0": "12 January 2026", "rx.0.strength": ""}}))
        assert reviewed["prescription_entries"][0]["strength"]["text"] == "Unreadable"
        assert reviewed["corrections"]["rx.0.strength"] == ""
