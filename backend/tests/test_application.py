from pathlib import Path
from collections import defaultdict
from os import environ
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from backend import config
from backend.api import accounts
from backend.auth import demo
from backend.database import connect
from backend.main import app

BASE = "http://127.0.0.1:8780"


@pytest.fixture()
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA", tmp_path)
    monkeypatch.setattr(config, "DB", tmp_path / "test.sqlite3")
    monkeypatch.setattr(config, "UPLOADS", tmp_path / "uploads")
    monkeypatch.setattr(demo, "CREDENTIALS", tmp_path / "demo.json")
    monkeypatch.setattr(config, "GROQ_KEY", "")
    monkeypatch.setattr(config, "PROVIDER", "groq")
    monkeypatch.setattr(config, "LOCAL_MEDICAL_MODEL", "")
    monkeypatch.setattr(config, "LOCAL_DEVELOPMENT", False)
    monkeypatch.setattr(accounts, "attempts", defaultdict(list))
    # TestClient's temporary directory is intentionally outside the app root.
    config.validate()
    return tmp_path


def signup(client, role="patient"):
    return client.post("/api/register", json={"email": f"{uuid4().hex}@example.test",
                                               "name": "Synthetic person", "role": role,
                                               "password": "temporary fiction 2026"})


def turn(client, text, **options):
    return client.post("/api/conversations/message", json={"text": text, **options})


def make_report(path):
    target = Image.new("RGB", (1380, 450), "white")
    face = Path(environ.get("WINDIR", "")) / "Fonts/consola.ttf"
    font = ImageFont.truetype(str(face), 33) if face.is_file() else ImageFont.load_default(size=30)
    pen = ImageDraw.Draw(target)
    for row, line in enumerate((
        "FICTIONAL LAB REPORT", "Test             Result     Unit      Reference range",
        "Glucose          93         mg/dL     70-100", "Haemoglobin      13.2       g/dL      12-16",
    )):
        pen.text((55, 55 + row * 76), line, fill="black", font=font)
    target.save(path)


def test_accounts_persistence_and_emergency(isolated):
    with TestClient(app, base_url=BASE) as patient, TestClient(app, base_url=BASE) as outside:
        assert signup(patient).status_code == 201
        cookie = patient.cookies.get("ezcare_simple")
        assert patient.post("/api/guest").status_code == 204
        assert patient.cookies.get("ezcare_simple") == cookie
        assert patient.get("/api/dashboard").json()["records"] == {}
        assert patient.put("/api/consent/records", json={"granted": True}).status_code == 204
        assert signup(outside, "doctor").status_code == 201
        assert outside.get("/api/dashboard").json()["patients"] == []
        response = turn(patient, "I cannot breathe")
        assert response.json()["assistant"]["kind"] == "emergency"
        conversation = response.json()["conversation"]
        assert outside.get(f"/api/conversations/{conversation}").status_code == 404
        assert outside.delete(f"/api/conversations/{conversation}").status_code == 404
        assert outside.post("/api/logout", headers={"origin": "https://other.example"}).status_code == 403
        missing_key = turn(patient, "Write a welcome line for a healthcare waiting room", cloud=True)
        assert missing_key.status_code == 503 and "GROQ_API_KEY" in missing_key.json()["detail"]
    with TestClient(app, base_url=BASE, cookies={"ezcare_simple": cookie}) as reopened:
        assert len(reopened.get(f"/api/conversations/{conversation}").json()) == 2
        assert reopened.post("/api/logout").status_code == 204
        assert reopened.get("/api/conversations").status_code == 401


def test_reports_actual_ocr_and_consent(isolated):
    with TestClient(app, base_url=BASE) as patient, TestClient(app, base_url=BASE) as outside:
        assert signup(patient).status_code == signup(outside).status_code == 201
        path = isolated / "fictional-labs.png"
        make_report(path)
        assert patient.post("/api/reports", files={"file": ("lab.png", path.read_bytes(), "image/png")}).status_code == 403
        for account in (patient, outside):
            assert account.put("/api/consent/records", json={"granted": True}).status_code == 204
        upload = patient.post("/api/reports", files={"file": ("lab.png", path.read_bytes(), "image/png")})
        assert upload.status_code == 201, upload.text[:200]
        draft = upload.json()
        assert draft["pages"][0]["method"] == "tesseract_ocr"
        assert any(item["value"]["text"] == "93" for item in draft["findings"] if item["value"])
        report = "/api/reports/" + draft["id"]
        assert outside.get(report).status_code == 404
        assert outside.get(report + "/original").status_code == 404
        assert outside.delete(report).status_code == 404
        updated = patient.put(report, json={"confirmed": True, "corrections": {"0.value": "94"}})
        assert updated.status_code == 200 and updated.json()["corrections"] == {"0.value": "94"}
        assert updated.json()["findings"][0]["value"]["text"] == draft["findings"][0]["value"]["text"]
        assert patient.get(report + "/original").content == path.read_bytes()
        response = turn(patient, "Read my report OCR", mode="records").json()
        assert response["assistant"]["local"][0]["items"]
        restored = patient.get("/api/conversations/" + response["conversation"]).json()
        assert "local" not in restored[-1]
        assert patient.put("/api/consent/records", json={"granted": False}).status_code == 204
        assert patient.get(report).status_code == 403
        assert patient.delete(report).status_code == 204
        with connect() as db:
            assert db.execute("SELECT count(*) FROM report_files").fetchone()[0] == 0


def test_readonly_discovery_and_terms(isolated):
    with TestClient(app, base_url=BASE) as client:
        r = client.post("/api/discovery", json={"place": "delhi", "radius_km": 5, "kinds": ["doctor"]})
        assert r.status_code == 200
        found = r.json()
        assert found["mode"] == "cached_openstreetmap" and found["listings"]
        assert all(row["kind"] == "doctor" and row["distance_km"] <= 5 and row["sources"] for row in found["listings"])
        hospitals = client.post("/api/discovery", json={"place": "delhi", "kinds": ["hospital"]}).json()
        assert hospitals["official_mode"] == "cached_official" and len(hospitals["official"]) == 4
        assert hospitals["listings"][0]["directions_url"].startswith("https://www.openstreetmap.org/directions?")
        assert client.post("/api/guest").status_code == 204
        response = turn(client, "4548-4", mode="laboratory").json()
        assert response["assistant"]["terminology"][0]["candidates"][0]["code"] == "4548-4"
        response = turn(client, "acetaminophen", mode="medication").json()
        assert response["assistant"]["terminology"][0]["candidates"]
