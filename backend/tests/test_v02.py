from datetime import UTC, datetime

from fastapi.testclient import TestClient

from backend import config
from backend.auth import demo
from backend.database import connect
from backend.main import app
from backend.providers import chat
from backend.rag.retrieval import digest, education, opposing_pair
from backend.services.documents import worker
from backend.services.documents.analysis import fields
from backend.tests.test_application import BASE, isolated, turn
from backend.tests.test_workspace import C, create_account, ok
from scripts.configure_local_accounts import configure
from scripts.evaluate_v02 import TABLE, picture, transcription


def test_local_accounts_require_enablement_and_loopback(isolated, monkeypatch):
    passwords = dict(zip(config.LOCAL_ACCOUNTS, ("offline-1", "offline-2"), strict=True))
    configure(passwords)
    with connect() as db:
        assert not db.execute("SELECT 1 FROM users WHERE email=?", (config.LOCAL_ACCOUNTS[0],)).fetchone()
    monkeypatch.setattr(config, "LOCAL_DEVELOPMENT", True)
    demo.seed()
    with TestClient(app, base_url=BASE, client=("127.0.0.1", 48000)) as local, TestClient(app, base_url=BASE) as remote:
        patient, doctor = [dict(email=email, password=password) for email, password in passwords.items()]
        assert remote.post("/api/login", json=patient).status_code == 401
        ok(local.post("/api/login", json=patient), 204)
        assert ok(local.get("/api/dashboard"))["records"]["history"]
        profile = ok(local.get("/api/workspace"))["profiles"][0]["id"]
        ok(local.put("/api/consent/records", json={"granted": False}), 204)
        configure(passwords)
        demo.seed()
        assert ok(local.get("/api/workspace"))["profiles"][0]["id"] == profile
        assert not ok(local.get("/api/workspace"))["consent"]
        ok(local.post("/api/login", json=doctor), 204)
        assert ok(local.get("/api/workspace"))["professional"]["status"] == "demo"
        cookie = local.cookies.get("ezcare_simple")
        with TestClient(app, base_url=BASE, cookies={"ezcare_simple": cookie}) as outside:
            assert outside.get("/api/workspace").status_code == 401
        monkeypatch.setattr(config, "LOCAL_DEVELOPMENT", False)
        demo.seed()
        assert local.get("/api/workspace").status_code == 401
        assert local.post("/api/login", json=doctor).status_code == 401


def test_registration_and_password_change_revoke_other_sessions(isolated):
    with TestClient(app, base_url=BASE) as patient, TestClient(app, base_url=BASE) as other:
        payload = {"name": "Test", "role": "patient", "password": "short", "email": "regular@example.test"}
        assert patient.post("/api/register", json=payload).status_code == 422
        payload.update(email=config.LOCAL_ACCOUNTS[0], password="long fictional password")
        assert patient.post("/api/register", json=payload).status_code == 422
        email, password = create_account(patient, "patient")
        ok(other.post("/api/login", json=dict(email=email, password=password)), 204)
        replacement = "updated fictional password"
        assert patient.put("/api/password", json=dict(current="wrong", replacement=replacement)).status_code == 403
        assert patient.put("/api/password", json=dict(current=password, replacement=password)).status_code == 422
        ok(patient.put("/api/password", json=dict(current=password, replacement=replacement)), 204)
        assert patient.get("/api/dashboard").status_code == 200
        assert other.get("/api/dashboard").status_code == 401
        assert other.post("/api/login", json=dict(email=email, password=password)).status_code == 401
        ok(other.post("/api/login", json=dict(email=email, password=replacement)), 204)


def test_guest_measurements_are_session_only_and_local(isolated):
    path = "/api/workspace/guest-tracking"
    with TestClient(app, base_url=BASE) as guest, TestClient(app, base_url=BASE) as stranger:
        assert guest.get(path).status_code == 401
        ok(guest.post("/api/guest"), 204)
        ok(stranger.post("/api/guest"), 204)
        key = ok(guest.post(path, json=dict(kind="weight", value="72.1", unit="kg",
                                            observed=datetime.now(UTC).isoformat())), 201)["id"]
        assert stranger.delete(f"{path}/{key}").status_code == 404
        assert ok(stranger.get(path)) == []
        result = ok(turn(guest, "Show my measurements"))
        assert result["assistant"]["local"][0]["items"][0]["note"] == "72.1 kg"
        assert "72.1" not in guest.get("/api/conversations/" + result["conversation"]).text
        ok(guest.post("/api/logout"), 204)
        with connect() as db:
            assert not db.execute("SELECT 1 FROM guest_measurements WHERE id=?", (key,)).fetchone()


def test_profile_context_and_followup_recheck_grants(isolated, monkeypatch):
    async def unexpected(*_args):
        raise AssertionError("A local record turn invoked a provider.")

    monkeypatch.setattr(chat, "generate", unexpected)
    with TestClient(app, base_url=BASE) as owner, TestClient(app, base_url=BASE) as caregiver:
        create_account(owner, "patient")
        email, _ = create_account(caregiver, "patient")
        ok(owner.put("/api/consent/records", json={"granted": True}), 204)
        profile = ok(owner.post("/api/workspace/profiles", json={"name": "Relative", "relationship": "parent"}), 201)["id"]
        path = f"/api/workspace/profiles/{profile}"
        ok(owner.post(path + "/records/medication", json={"title": "Family-only example"}), 201)
        assert not ok(turn(caregiver, "My medicines", mode="records", profile=profile, cloud=True))["assistant"]["local"][0].get("items")
        ok(owner.put(path + "/caregiver", json={**C, "email": email}), 204)
        allowed = ok(turn(caregiver, "My medicines", mode="records", profile=profile, cloud=True))
        assert allowed["assistant"]["local"][0]["items"][0]["title"] == "Family-only example"
        assert "Family-only" not in caregiver.get("/api/conversations/" + allowed["conversation"]).text
        ok(owner.put(path + "/caregiver", json={**C, "email": email, "granted": False}), 204)
        followup = ok(turn(caregiver, "the latest", conversation=allowed["conversation"], mode="records", profile=profile))
        assert not followup["assistant"]["local"][0].get("items")


def test_public_context_and_model_first_routing(isolated, monkeypatch):
    model_messages = []
    queries = []

    async def model(messages, _tools):
        model_messages.append(messages)
        return {"role": "assistant", "content": "Hello from the fictional test."}

    async def evidence(query, **_options):
        queries.append(query)
        return [dict(title="Asthma", excerpt="Asthma background information.")], "lexical"

    monkeypatch.setattr(chat, "generate", model)
    monkeypatch.setattr("backend.agents.workflow.aeducation", evidence)
    with TestClient(app, base_url=BASE) as guest:
        ok(guest.post("/api/guest"), 204)
        assert ok(turn(guest, "Write a welcome line for a healthcare waiting room", cloud=True))["assistant"]["kind"] == "model"
        assert not queries
        local = ok(turn(guest, "Asthma", cloud=False))
        topic = local["conversation"]
        assert ok(turn(guest, "And its symptoms?", conversation=topic))["assistant"]["kind"] == "evidence"
        assert queries[-1].startswith("asthma ")
        assert "_topic" not in guest.get("/api/conversations/" + topic).text
        assert ok(turn(guest, "Describe a fictional healthcare waiting room", conversation=topic, cloud=True))["assistant"]["kind"] == "model"
        assert "Asthma" not in str(model_messages[-1])


def test_reviewed_reference_hash_and_exact_opposition():
    rows, method = education("What does HbA1c mean?")
    assert method == "reviewed_reference" and len(rows) == 1
    source = rows[0]
    assert source["url"].startswith("https://www.niddk.nih.gov/")
    assert digest(source["excerpt"].encode()) == source["sha256"]
    left = dict(document="first", excerpt="Fictional marker is used in the lab panel.")
    right = dict(document="second", excerpt="Fictional marker is not used in the lab panel.")
    assert opposing_pair([left, right], {"marker"}) == [left, right]
    assert not opposing_pair([left, {**right, "document": "first"}], {"marker"})


def test_fallback_batches_uncertain_pages_and_preserves_alternates(monkeypatch):
    pages = [dict(number=i, lines=[{"text": "original"}], confidence=.65) for i in (1, 2, 3)]
    calls = []

    def alternative(_path, _kind, numbers):
        calls.append(numbers)
        return [dict(number=i, lines=[{"text": "alternate"}], confidence=.91) for i in sorted(numbers)]

    monkeypatch.setattr(worker, "paddle", alternative)
    monkeypatch.setattr(worker, "table_rows", lambda _result: (0, 0))
    worker.review_fallback(None, "pdf", pages)
    assert calls == [{1, 2}]
    assert [page.get("alternate_lines") for page in pages] == [("alternate",), ("alternate",), None]


def test_tesseract_restores_header_alignment_and_keeps_literal_values(isolated, monkeypatch):
    monkeypatch.setenv("EZCARE_OCR_ENGINE", "tesseract")
    monkeypatch.setenv("EZCARE_TESSERACT_PATH", str(config.OCR))
    target = isolated / "column-split.png"
    picture(TABLE, "clean").save(target)
    result = worker.extract(target, "image/png")
    assert "alternate_page_segmentation" in result.pages[0].preprocessing
    rows, _, _ = transcription(result)
    assert rows[("glucose", "93", "mg/dl", "70-100")] == 1
    assert rows[("haemoglobin", "13.2", "g/dl", "12-16")] == 1
    for row in fields(result)[0]:
        if row.value:
            value = row.value
            source = result.pages[value.page - 1].lines[value.line].text
            assert source[value.start:value.end] == value.text
