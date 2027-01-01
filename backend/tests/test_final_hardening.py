import asyncio
import importlib
import json
import re
from uuid import uuid4

import httpx
import pytest

from backend import config
from backend.database import connect
from backend.providers import chat
from backend.services.documents.analysis import displayed, fields
from backend.services.documents.contracts import Extraction, Line, Page
from backend.services.documents.limits import REPORT_WORKERS, DocumentError
from backend.services.documents import pipeline
from backend.services.documents.worker import extract
from backend.tests.test_application import isolated
from backend.tests.test_product_v03 import local
from backend.tests.test_v051 import login, pdf_fixture, setup_demo
from scripts.backup_database import backup, restore
from scripts.seed_track_b import report_pdf


def synthetic_panel():
    return (
        "Collected: 14/02/2026",
        "Patient Name: Fictional Canary",
        "Date of birth: 16/02/1982",
        "Complete blood count panel",
        "| Test | Result | Unit | Biological Ref. Interval | Flag | Method |",
        "| Hemoglobin | 12.8 | g/dL | 12.0 – 15.5 | | Photometry |",
        "| White blood cells | 10.8 | 10^3/uL | 4.0–10.0 | H | Impedance |",
        "Method: Spectrophotometry",
        "Interpretation: Material from the laboratory only.",
        "Lipid profile",
        "| Unit | Ref. interval | Analyte | Observed value |",
        "| mg/dL | < 200 | Total cholesterol | 189 |",
        "Thyroid profile",
        "| Parameter | Result | Unit | Biological Reference Interval |",
        "| Thyroid stimulating hormone | 3.1 | mIU/L | Adults 0.4–4.0 |",
        "| | | | Pregnancy 0.1–2.5 |",
        "| Free T4 | | ng/dL | 0.8–1.8 |",
        "Vitamin profile",
        "| Test | Results | Units | Ref. range |",
        "| Vitamin D | 24 | ng/mL | 20–50 |",
        "Liver function panel",
        "| Test | Result | Unit | Normal range |",
        "| Alanine aminotransferase | 28 | U/L | 7–56 |",
        "Kidney function panel",
        "| Test | Result | Unit | Range |",
        "| Creatinine | 1.2 | mg/dL | 0.6–1.1 |",
        "Urinalysis panel",
        "| Test | Result | Unit | Range |",
        "| Urine protein | Negative | | Negative |",
    )


def test_fictional_panel_gold_fields_have_literal_source_locations():
    source = synthetic_panel()
    extraction = Extraction(sha256="synthetic", pages=(Page(
        number=1, method="embedded_pdf_text", lines=tuple(Line(text=item) for item in source),
    ),))
    actual, headings, dates, _ = fields(extraction)
    expected = [
        ("Hemoglobin", "12.8", "g/dL", "12.0 – 15.5"),
        ("White blood cells", "10.8", "10^3/uL", "4.0–10.0"),
        ("Total cholesterol", "189", "mg/dL", "< 200"),
        ("Thyroid stimulating hormone", "3.1", "mIU/L", "Adults 0.4–4.0\nPregnancy 0.1–2.5"),
        ("Free T4", None, "ng/dL", "0.8–1.8"),
        ("Vitamin D", "24", "ng/mL", "20–50"),
        ("Alanine aminotransferase", "28", "U/L", "7–56"),
        ("Creatinine", "1.2", "mg/dL", "0.6–1.1"),
        ("Urine protein", "Negative", None, "Negative"),
    ]
    assert [tuple(displayed(getattr(row, key)) for key in ("test_name", "value", "unit", "reference_range"))
            for row in actual] == expected
    assert len(headings) == 7 and [item.text for item in dates] == ["Collected: 14/02/2026"]
    assert actual[1].report_flag.text == "H" and actual[1].method.text == "Spectrophotometry"
    assert actual[3].comparison == "not_compared"
    for item in actual:
        for key in ("test_name", "value", "unit", "reference_range", "report_flag", "method", "panel"):
            if (located := getattr(item, key)):
                for span in (located, *located.continuations):
                    assert source[span.line][span.start:span.end] == span.text


def test_recoverable_cross_reference_preserves_reader_admission(isolated):
    for active in (False, True):
        body = pdf_fixture(1, form=True, active=active)
        changed = re.sub(rb"(startxref\s+)(\d+)", lambda match: match[1] + str(int(match[2]) + 1).encode(), body)
        assert body != changed
        path = isolated / "fictional-structure.pdf"
        path.write_bytes(changed)
        if active:
            with pytest.raises(ValueError, match="active content"):
                extract(path, "application/pdf")
        else:
            parsed = extract(path, "application/pdf")
            assert len(parsed.pages) == 1
            assert any("recovered" in item for item in parsed.pages[0].review_notes)


def test_payload_minimization_inspects_actual_provider_requests(isolated, monkeypatch):
    monkeypatch.setattr(config, "LOCAL_MEDICAL_MODEL", "local-fictional")
    monkeypatch.setattr(config, "GROQ_KEY", "fixture-key")
    groq, ollama = chat.GroqProvider, chat.OllamaProvider
    outgoing = {"groq": [], "ollama": []}

    def remote(request):
        outgoing["groq"].append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {
            "role": "assistant", "content": "Welcome to the fictional healthcare clinic."
        }}]})

    def onsite(request):
        outgoing["ollama"].append(json.loads(request.content))
        return httpx.Response(200, json={"done": True, "message": {
            "role": "assistant", "content": "The local report can be reviewed against the original."
        }})

    monkeypatch.setattr(chat, "GroqProvider", lambda *args: groq(*args, transport=httpx.MockTransport(remote)))
    monkeypatch.setattr(chat, "OllamaProvider", lambda *args, **kwargs: ollama(
        *args, **kwargs, transport=httpx.MockTransport(onsite)))
    contact = "privacy-canary [at] example [dot] test"
    asyncio.run(chat.local_medical([{"role": "user", "content": json.dumps({
        "text": f"Patient Name: Fictional Canary; UHID: CANARY-711\n{contact}\nHemoglobin 12.8 g/dL"
    })}]))
    raw = json.dumps(outgoing["ollama"][-1])
    assert not any(canary in raw for canary in ("Fictional Canary", "CANARY-711", "privacy-canary"))
    assert all(item in raw for item in ("[PATIENT_NAME]", "[PATIENT_ID]", "[EMAIL_ADDRESS]", "12.8 g/dL"))
    with local() as client:
        client.post("/api/guest").raise_for_status()
        response = client.post("/api/conversations/message", json={"text": "Write a greeting for a healthcare waiting room."})
        assert response.json()["assistant"]["provider"] == "groq"
        conversation = response.json()["conversation"]
        with connect() as db:
            db.execute("UPDATE messages SET text=? WHERE conversation=? AND role='user' AND shareable=1",
                       ("An anonymized patient record includes confidential context. " + contact, conversation))
        response = client.post("/api/conversations/message", json={
            "conversation": conversation, "text": "Write a second greeting for the healthcare waiting room."
        })
        assert response.json()["assistant"]["provider"] == "ollama"
        assert len(outgoing["groq"]) == 1 and "privacy-canary" not in json.dumps(outgoing)


def test_public_discovery_transmits_only_fixed_public_city_parameters(isolated, monkeypatch):
    module = importlib.import_module("backend.services.discovery.search")
    monkeypatch.setattr(config, "LIVE", True)
    monkeypatch.setattr(module, "cache", {})
    monkeypatch.setattr(module, "network", asyncio.Lock())
    original = httpx.AsyncClient
    requests = []

    def capture(request):
        requests.append(request)
        return httpx.Response(200, json={"elements": []})

    monkeypatch.setattr(module.httpx, "AsyncClient", lambda **kwargs: original(
        **kwargs, transport=httpx.MockTransport(capture)))
    with local() as client:
        client.post("/api/guest").raise_for_status()
        client.post("/api/discovery", json={"place": "pune", "kinds": ["hospital"], "live": True}).raise_for_status()
        client.post("/api/discovery", json={"latitude": 12.97015, "longitude": 77.59186,
                    "kinds": ["hospital"], "live": True}).raise_for_status()
        client.post("/api/discovery", json={"place": "chennai", "kinds": ["hospital"], "live": True,
                    "directory_query": "98765 43210"}).raise_for_status()
        client.put("/api/conversations/online-assistance", json={"enabled": False}).raise_for_status()
        client.post("/api/discovery", json={"place": "mumbai", "kinds": ["hospital"], "live": True}).raise_for_status()
    # The personal coordinates and revoked session never produced a network request.
    assert requests and all("12.97015" not in str(request.url) and "98765" not in str(request.url) for request in requests)
    assert len(requests) == 1


def test_deleted_attachment_clears_context_and_refuses_batch_replay(isolated):
    with local() as client:
        client.post("/api/guest").raise_for_status()
        payload = {"batch": uuid4().hex, "text": "Review the attached lab report."}
        files = {"files": ("fictional.pdf", report_pdf(), "application/pdf")}
        turn = client.post("/api/conversations/attachments", data=payload, files=files).json()
        document = client.get("/api/reports").json()[0]["id"]
        assert client.delete(f"/api/reports/{document}").status_code == 204
        assert client.get(f"/api/reports/{document}/original").status_code == 404
        replay = client.post("/api/conversations/attachments", data=payload, files=files)
        assert replay.status_code == 409
        with connect() as db:
            assert db.execute("SELECT count(*) FROM messages WHERE conversation=? AND json_extract(metadata,'$._context.document') IS NOT NULL",
                              (turn["conversation"],)).fetchone()[0] == 0


def test_contextual_report_compare_and_review_stay_scoped(isolated, monkeypatch):
    setup_demo(isolated, monkeypatch)
    with local() as client:
        login(client, "patient")
        report = client.post("/api/conversations/message", json={"text": "What does my blood test report indicate?"})
        assert report.status_code == 200 and "Extracted fields" in report.text
        conversation = report.json()["conversation"]
        flagged = client.post("/api/conversations/message", json={
            "text": "Which values are outside the printed reference ranges?", "conversation": conversation,
        })
        assert flagged.status_code == 200 and "range" in flagged.text
        matched = client.post("/api/conversations/message", json={"text": "Compare my previous and current reports."})
        assert matched.status_code == 200 and "Matched printed lab values" in matched.text


def test_named_report_parameter_keeps_reviewed_reference_when_model_abstains(isolated, monkeypatch):
    care_chat = importlib.import_module("backend.agents.care_chat")

    async def abstain(question, sources, language, *, personal):
        assert personal and "HbA1c" in question
        assert any("three months" in source["excerpt"] for source in sources)
        return None

    monkeypatch.setattr(care_chat, "explain", abstain)
    original = report_pdf(("FICTIONAL HEALTH CHECKUP", "Test               Result        Unit          Reference range",
                           "HbA1c              5.4           %             4.0-5.6"))
    with local() as client:
        client.post("/api/guest").raise_for_status()
        report = client.post("/api/conversations/attachments", data={"batch": uuid4().hex, "text": "Review this report."},
                             files={"files": ("fictional.pdf", original, "application/pdf")})
        report.raise_for_status()
        follow = client.post("/api/conversations/message", json={"conversation": report.json()["conversation"],
                             "text": "Explain HbA1c and what it measures in this report."})
        follow.raise_for_status()
        reply = follow.json()["assistant"]
        assert {"Requested report parameter", "Reviewed reference"} <= {item["title"] for item in reply["cards"]}
        assert len(reply["citations"]) == 1 and reply["citations"][0]["url"].startswith("https://www.niddk.nih.gov/")
        assert reply.get("provider") is None


def test_demo_backup_cannot_restore_into_ordinary_environment(isolated, monkeypatch):
    setup_demo(isolated, monkeypatch)
    snapshot = backup(isolated / "demo-backup.sqlite3")
    normal = isolated / "ordinary.sqlite3"
    monkeypatch.setattr(config, "DB", normal)
    monkeypatch.setattr(config, "FICTIONAL_DEMO", False)
    with pytest.raises(ValueError, match="same environment"):
        restore(snapshot, isolated / "safety.sqlite3")
    assert not normal.exists()


def test_backup_restore_recovers_original_after_restart_and_revokes_session(isolated):
    credentials = {"email": "restart-check@example.test", "password": "Fictional test phrase 510"}
    original = report_pdf()
    with local() as client:
        account = client.post("/api/register", json={**credentials, "name": "Fictional Restart Check", "role": "patient"})
        assert account.status_code == 201
        assert client.post("/api/login", json=credentials).status_code == 204
        assert client.put("/api/consent/records", json={"granted": True}).status_code == 204
        report = client.post("/api/reports", files={"file": ("fictional-restore.pdf", original, "application/pdf")})
        assert report.status_code == 201
        report_url = "/api/reports/" + report.json()["id"]
        assert client.get(report_url + "/original").content == original
        cookies = dict(client.cookies)

    snapshot = backup(isolated / "snapshot.sqlite3")
    with local() as client:
        client.cookies.update(cookies)
        assert client.get(report_url + "/original").content == original
        assert client.delete(report_url).status_code == 204
        assert client.get(report_url + "/original").status_code == 404

    safety = isolated / "pre-restore.sqlite3"
    restore(snapshot, safety)
    with local() as client:
        client.cookies.update(cookies)
        assert client.get(report_url + "/original").status_code == 401
        client.cookies.clear()
        assert client.post("/api/login", json=credentials).status_code == 204
        assert client.get(report_url + "/original").content == original
    assert safety.is_file() and safety.with_suffix(".sha256").is_file()


def test_report_worker_admission_releases_cancelled_slots(isolated, monkeypatch):
    async def verify():
        finish = asyncio.Event()

        async def fake_worker(*args, **kwargs):
            await finish.wait()
            return "complete"

        monkeypatch.setattr(pipeline, "_extract", fake_worker)
        active = [asyncio.create_task(pipeline.extract(isolated / "fixture.pdf", "application/pdf"))
                  for _ in range(REPORT_WORKERS)]
        await asyncio.sleep(0)
        try:
            with pytest.raises(DocumentError, match="processing other documents"):
                await pipeline.extract(isolated / "fixture.pdf", "application/pdf")
        finally:
            for item in active:
                item.cancel()
            await asyncio.gather(*active, return_exceptions=True)
        finish.set()
        assert await pipeline.extract(isolated / "fixture.pdf", "application/pdf") == "complete"

    asyncio.run(verify())
