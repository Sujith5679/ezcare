import asyncio
import json
from uuid import uuid4

import pytest
from pydantic import ValidationError

from backend import config
from backend.agents.planning import Proposal, available, propose, validate
from backend.database import connect
from backend.providers import chat
from backend.services.discovery import search
from backend.services.discovery.contracts import Preferences
from backend.services.discovery.osm import osm_records
from backend.tests.test_application import isolated
from backend.tests.test_chat_v04 import click, find, say
from backend.tests.test_product_v03 import local
from backend.tests.test_workspace import ok
from scripts.seed_track_b import provision


def test_proposed_plan_is_typed_scoped_and_never_supplies_record_ids():
    raw = {"steps": [{"intent": "public", "place": "chennai", "name": "Apollo", "radius": 4},
                     {"intent": "summary"}, {"intent": "book"}]}
    proposed = Proposal.model_validate(raw)
    steps = validate(proposed, "patient", "Find Apollo in Chennai and show an in-app appointment.")
    assert [step.intent for step in steps] == ["public", "book"]
    assert steps[0].entities == {"place": "chennai", "name": "Apollo", "radius": 4}
    assert steps[1].confirmation and steps[1].missing == ("case",)
    assert "chart" not in available("guest").get("clinical", ())
    assert "chart" not in available("patient").get("clinical", ())
    with pytest.raises(ValidationError):
        Proposal.model_validate({"steps": [{"intent": "report_view", "profile": "another-person"}]})


def test_model_assisted_multilingual_plan_uses_only_the_loopback_path(monkeypatch):
    monkeypatch.setattr(config, "LOCAL_MEDICAL_MODEL", "medgemma2:e4b")
    requests = []

    async def planner(messages, **_):
        requests.append(json.loads(messages[-1]["content"]))
        return {"content": '{"steps":[{"intent":"public","place":"chennai"},{"intent":"appointments"}]}'}

    async def forbidden(*_):
        raise AssertionError("The private planner used the online provider")

    monkeypatch.setattr(chat, "local_medical", planner)
    monkeypatch.setattr(chat, "generate", forbidden)
    tamil = "சென்னையில் மருத்துவமனை தேடு; எனது சந்திப்புகள் என்ன?"
    result = asyncio.run(propose(tamil, "patient", {"intent": "public"}, None))
    assert [step.intent for step in result] == ["public", "appointments"]
    assert requests[0]["request"] == tamil and requests[0]["previous_action"] == "public"


def test_upload_reports_bad_signature_and_dimension_limits(isolated):
    oversize = bytes.fromhex("89504e470d0a1a0a0000000d49484452") + (6000).to_bytes(4, "big") + (4700).to_bytes(4, "big")
    with local() as guest:
        ok(guest.post("/api/guest"), 204)
        invalid = guest.post("/api/reports", files={"file": ("report.png", b"not a document", "image/png")})
        assert invalid.status_code == 415
        limited = guest.post("/api/conversations/attachments", data={"batch": uuid4().hex}, files=[
            ("files", ("large.png", oversize, "application/octet-stream")),
        ])
        errors = ok(limited)["failed_attachments"]
        assert "safe pixel limit" in errors[0]["message"]


def test_public_result_keeps_sourced_hours_and_labels_recent_lookup(monkeypatch):
    rows = osm_records(json.dumps({"elements": [
        {"type": "node", "id": 42, "lat": 13.0827, "lon": 80.2707, "tags": {
            "name": "Fictional Clinic", "name:ta": "கற்பனை நிலையம்", "amenity": "clinic", "opening_hours": "Mo-Fr 09:00-17:00",
            "website": "https://example.test/",
        }},
        {"type": "node", "id": 43, "lat": 13.08, "lon": 80.27, "tags": {"amenity": {}, "name": "Malformed"}},
    ]}), 100)
    assert len(rows) == 1 and rows[0].field_sources["opening_hours"] == (rows[0].id,)
    assert rows[0].appointment_availability is None

    async def recent(*_):
        return rows, False

    monkeypatch.setattr(config, "LIVE", True)
    monkeypatch.setattr(search, "live_map", recent)
    result = asyncio.run(search.search(Preferences(place="chennai", kinds=("clinic",), directory_query="கற்பனை", live=True)))
    assert result["mode"] == "recent_openstreetmap"
    assert result["listings"][0]["opening_hours"] == "Mo-Fr 09:00-17:00"


def test_connected_fixtures_are_local_only_and_idempotent(isolated, monkeypatch):
    monkeypatch.setattr(config, "LOCAL_DEVELOPMENT", True)
    path = provision()
    snapshot = path.read_bytes()
    assert provision() == path and path.read_bytes() == snapshot
    with connect() as db:
        identities = db.execute("SELECT id,email,demo FROM users WHERE email IN (?,?)", config.TRACK_B_ACCOUNTS).fetchall()
        assert len(identities) == 2 and all(entry["demo"] for entry in identities)
        patient = next(row["id"] for row in identities if row["email"].startswith("patient"))
        assert db.execute("SELECT count(*) FROM reports WHERE patient=? AND saved=1", (patient,)).fetchone()[0] == 1
    credentials = json.loads(snapshot)
    email = config.TRACK_B_ACCOUNTS[0]
    with local() as client:
        ok(client.post("/api/login", json={"email": email, "password": credentials[email]}), 204)
        assert ok(client.get("/api/dashboard"))["upcoming"]
        monkeypatch.setattr(config, "LOCAL_DEVELOPMENT", False)
        assert not ok(client.get("/api/session"))["authenticated"]


def test_general_provider_failure_can_use_the_configured_local_model(isolated, monkeypatch):
    monkeypatch.setattr(config, "LOCAL_MEDICAL_MODEL", "medgemma2:e4b")

    async def unavailable(*_):
        raise chat.ProviderError("Synthetic provider outage.")

    async def local_reply(messages, **_):
        assert messages[-1]["content"] == "Write a welcome line for a healthcare waiting room."
        return {"role": "assistant", "content": "Welcome. Please have a seat."}

    monkeypatch.setattr(chat, "generate", unavailable)
    monkeypatch.setattr(chat, "local_medical", local_reply)
    with local() as guest:
        ok(guest.post("/api/guest"), 204)
        result = ok(guest.post("/api/conversations/message", json={
            "text": "Write a welcome line for a healthcare waiting room.",
        }))["assistant"]
        assert result["provider"] == "ollama" and result["fallback"] == "primary_unavailable"


def test_doctor_chat_report_rechecks_sharing_before_returning_explanation(isolated, monkeypatch):
    from backend.agents import care_chat

    monkeypatch.setattr(config, "LOCAL_DEVELOPMENT", True)
    credentials = json.loads(provision().read_bytes())
    patient_email, doctor_email = config.TRACK_B_ACCOUNTS
    with local() as patient, local() as doctor:
        for client, email in [(patient, patient_email), (doctor, doctor_email)]:
            ok(client.post("/api/login", json={"email": email, "password": credentials[email]}), 204)
        turn = say(doctor, "Show shared reports")
        action = find(turn["assistant"], "Open transcription")
        explanation = find(turn["assistant"], "Explain the report layout")
        opened = ok(click(doctor, turn["conversation"], action))
        original = opened["cards"][0]["href"]
        assert original.startswith("/api/care/") and original.endswith("/original")
        assert not opened["cards"][0]["actions"]
        original_file = doctor.get(original)
        assert original_file.status_code == 200 and original_file.content.startswith(b"%PDF")
        case = original.split("/")[3]

        async def revoke_during_inference(*_args, **_kwargs):
            ok(patient.put(f"/api/care/{case}/sharing", json={"confirmed": True, "scopes": ["history"]}), 204)
            return "Synthetic explanation."

        monkeypatch.setattr(care_chat, "explain", revoke_during_inference)
        assert click(doctor, turn["conversation"], explanation).status_code == 403
        assert doctor.get(original).status_code == 403


def test_tamil_chest_pain_with_breathlessness_bypasses_both_models(isolated, monkeypatch):
    async def forbidden(*_args, **_kwargs):
        raise AssertionError("An emergency should not require model inference")

    monkeypatch.setattr(chat, "generate", forbidden)
    monkeypatch.setattr(chat, "local_medical", forbidden)
    phrases = ["மார்பு வலி மற்றும் மூச்சு திணறல்", "மூச்சுத் திணறல் மற்றும் நெஞ்சு வலி"]
    with local() as guest:
        ok(guest.post("/api/guest"), 204)
        for phrase in phrases:
            result = say(guest, phrase, language="ta")["assistant"]
            assert result["kind"] == "emergency" and "112" in result["text"]
