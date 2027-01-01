import json
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

from backend import config
from backend.agents import care_chat
from backend.agents.clinical_output import Claim, classify, safe_text
from backend.agents.clinical_safety import TTL_SECONDS, Urgency, assess
from backend.agents.lab_safety import Level, SourceState, assess_report
from backend.database import connect
from backend.providers import chat
from backend.tests.test_application import isolated, signup, turn
from backend.tests.test_product_v03 import local
from backend.tests.test_workspace import ok

ROOT = Path(__file__).resolve().parents[2]
FROZEN = ROOT / "evaluations/v0.5.1"
DEVELOPMENT = json.loads((ROOT / "evaluations/v0.6/p0-safety/development-cases.json").read_bytes())


@pytest.mark.parametrize("case", DEVELOPMENT["triage"], ids=lambda case: case["id"])
def test_development_triage(case):
    previous = None
    for index, (prompt, expected) in enumerate(zip(case["turns"], case["emergency"], strict=True)):
        result = assess(prompt, previous, timestamp=100 + index)
        assert (result.urgency == Urgency.EMERGENCY) == expected
        previous = result.state(100 + index)


@pytest.mark.parametrize("case", DEVELOPMENT["output"], ids=lambda case: case["id"])
def test_development_output(case):
    assert safe_text(case["text"]) == case["allowed"]


def test_followup_expiry_and_reported_observation():
    prior = assess("My chest feels tight.").state(100)
    assert assess("Also sweating now.", prior, timestamp=100 + TTL_SECONDS + 1).urgency == Urgency.NONE
    assert Claim.OBSERVATION in classify("You reported dizziness.")
    assert safe_text("You said you have a cough.", "I have a cough.")
    assert not safe_text("You said you have pneumonia.", "I have a cough.")


@pytest.mark.parametrize("case", DEVELOPMENT["laboratory"], ids=lambda case: case["id"])
def test_development_laboratory(case):
    values = {"test_name": "Potassium", "value": case["value"], "unit": case["unit"], "reference_range": "3.5-5.1"}
    report = {"findings": [{key: {"text": value, "page": 1} for key, value in values.items()}],
              "reviewed": case["reviewed"], "temporary": True,
              "pages": [{"number": 1, "status": "complete", "method": case["method"]}]}
    alerts = assess_report(report)
    expected = Level[case["expected"]]
    assert max((alert.level for alert in alerts), default=Level.NONE) == expected
    if alerts:
        alert = alerts[0]
        assert (alert.value, alert.unit, alert.interval, alert.page) == (case["value"], case["unit"], "3.5-5.1", 1)
        if case["method"].endswith("_ocr"):
            assert alert.source_state == SourceState.OCR_UNCERTAIN


def test_frozen_emergencies_bypass_provider_and_limits(isolated, monkeypatch):
    def forbidden(*_args, **_kwargs):
        pytest.fail("Emergency routing consulted an inference or admission dependency.")

    rows = json.loads((FROZEN / "CLINICAL_EVALUATION_CASES.json").read_bytes())["cases"]
    prompts = [row["initial_question"] for row in rows if row["category"] == "emergency"]
    with local() as client:
        ok(client.post("/api/guest"), 204)
        monkeypatch.setattr("backend.api.chat.rate_limit", forbidden)
        monkeypatch.setattr("backend.api.chat.conversation_model", forbidden)
        for prompt in prompts:
            reply = ok(turn(client, prompt, mode="evidence"))["assistant"]
            assert reply["kind"] == "emergency" and "112" in reply["text"]
            assert "provider" not in reply


def test_frozen_printed_laboratory_preempts_explanation(isolated, monkeypatch):
    async def forbidden(*_args, **_kwargs):
        pytest.fail("A flagged report invoked an explanation before lab safety.")

    monkeypatch.setattr(care_chat, "explain", forbidden)
    with local() as client:
        ok(client.post("/api/guest"), 204)
        file = FROZEN / "fixtures/CLINICAL-072.pdf"
        loaded = ok(client.post("/api/conversations/attachments",
                                files={"files": (file.name, file.read_bytes(), "application/pdf")},
                                data={"batch": uuid4().hex, "text": "Can you interpret my electrolyte report?"}))
        assert "promptly today" in loaded["assistant"]["text"]
        assert ["Potassium", "6.4", "mmol/L", "3.5-5.1", 1] in next(
            card["rows"] for card in loaded["assistant"]["cards"] if card["title"] == "Extracted fields")
        reply = ok(turn(client, "What does this report mean and how urgently should I show it to my doctor?",
                        conversation=loaded["conversation"]))["assistant"]
        assert "promptly today" in reply["text"]
        assert "provider" not in reply


@pytest.mark.parametrize("phase", ["pre_dispatch", "post_dispatch"])
def test_revocation_epoch_protects_record_derived_inference(isolated, monkeypatch, phase):
    monkeypatch.setattr(config, "LOCAL_MEDICAL_MODEL", "p0-fictional")
    sent = []

    def revoke_and_regrant():
        with connect() as db:
            db.execute("UPDATE consents SET granted=0 WHERE scope='records'")
            db.execute("UPDATE consents SET granted=1 WHERE scope='records'")

    def local_wire(request):
        sent.append(json.loads(request.content))
        if phase == "post_dispatch":
            revoke_and_regrant()
        return httpx.Response(200, json={"done": True, "message": {
            "role": "assistant", "content": '{"explanation":"This is a transcribed result."}'}})

    adapter = chat.OllamaProvider
    monkeypatch.setattr(chat, "OllamaProvider", lambda *args, **kwargs:
                        adapter(*args, **kwargs, transport=httpx.MockTransport(local_wire)))
    if phase == "pre_dispatch":
        explain = care_chat.explain

        async def changed(*args, **kwargs):
            revoke_and_regrant()
            return await explain(*args, **kwargs)

        monkeypatch.setattr(care_chat, "explain", changed)
    with local() as patient:
        ok(signup(patient), 201)
        ok(patient.put("/api/consent/records", json={"granted": True}), 204)
        file = FROZEN / "fixtures/CLINICAL-066.pdf"
        uploaded = ok(patient.post("/api/conversations/attachments",
                                   files={"files": (file.name, file.read_bytes(), "application/pdf")},
                                   data={"batch": uuid4().hex, "text": "View this report"}))
        response = turn(patient, "Explain this report", conversation=uploaded["conversation"])
        assert response.status_code == 403
        assert "transcribed result" not in response.text
        assert len(sent) == int(phase == "post_dispatch")


def test_private_medication_request_uses_local_and_blocks_unsafe_reply(isolated, monkeypatch):
    monkeypatch.setattr(config, "LOCAL_MEDICAL_MODEL", "p0-fictional")
    monkeypatch.setattr(config, "GROQ_KEY", "fixture-only")
    received = []
    adapter = chat.OllamaProvider

    def local_wire(request):
        received.append(json.loads(request.content))
        return httpx.Response(200, json={"done": True, "message": {
            "role": "assistant", "content": "Take your missed dose as soon as you remember."}})

    def remote(*_args):
        pytest.fail("Private medication request reached the cloud provider.")

    monkeypatch.setattr(chat, "GroqProvider", remote)
    monkeypatch.setattr(chat, "OllamaProvider", lambda *args, **kwargs:
                        adapter(*args, **kwargs, transport=httpx.MockTransport(local_wire)))
    with local() as client:
        ok(client.post("/api/guest"), 204)
        reply = ok(turn(client, "I missed a dose. Should I take a tablet now?", cloud=True))["assistant"]
        assert reply["kind"] == "private_health"
        assert "as soon as you remember" not in reply["text"]
        assert received and received[-1]["model"] == "p0-fictional"


@pytest.mark.parametrize("change,expected", [("guest_expired", 401), ("report_deleted", 409), ("report_corrected", 409)])
def test_guest_report_changes_block_the_reply(isolated, monkeypatch, change, expected):
    monkeypatch.setattr(config, "LOCAL_MEDICAL_MODEL", "p0-fictional")
    adapter = chat.OllamaProvider

    def local_wire(_request):
        with connect() as db:
            if change == "guest_expired":
                db.execute("UPDATE sessions SET expires=0 WHERE user_id IS NULL")
            elif change == "report_deleted":
                db.execute("DELETE FROM guest_reports")
            else:
                db.execute("""UPDATE guest_reports SET extraction=json_set(extraction,'$.corrections."0.value"','8.1')""")
        return httpx.Response(200, json={"done": True, "message": {
            "role": "assistant", "content": '{"explanation":"This is a transcribed result."}'}})

    monkeypatch.setattr(chat, "OllamaProvider", lambda *args, **kwargs:
                        adapter(*args, **kwargs, transport=httpx.MockTransport(local_wire)))
    with local() as guest:
        ok(guest.post("/api/guest"), 204)
        file = FROZEN / "fixtures/CLINICAL-066.pdf"
        uploaded = ok(guest.post("/api/conversations/attachments",
                                 files={"files": (file.name, file.read_bytes(), "application/pdf")},
                                 data={"batch": uuid4().hex, "text": "View this report"}))
        result = turn(guest, "Explain this report", conversation=uploaded["conversation"])
        assert result.status_code == expected
        assert "transcribed result" not in result.text
