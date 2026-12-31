import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from backend import config
from backend.providers import chat
from backend.services.scheduler import run_due
from backend.tests.test_application import isolated, make_report
from backend.tests.test_product_v03 import OPS, attach, local, professional, profile_id, review, signup
from backend.tests.test_workspace import C, ok
from scripts.configure_admin import provision


def say(client, text, conversation=None, **fields):
    return ok(client.post("/api/conversations/message",json={"text":text,"conversation":conversation,**fields}))


def find(message,label):
    return next(a for c in message["cards"] for a in c["actions"] if a["label"]==label)


def click(client,conversation,action,event="select",values=None):
    return client.post(f"/api/conversations/{conversation}/interact",json={"id":action["id"],"event":event,"values":values or {}})


def stage(client, turn, label, values=None):
    dialog=ok(click(client,turn["conversation"],find(turn["assistant"],label),values=values))
    return find(dialog,"Confirm")


def test_chat_measurements_recurring_consent_and_idempotency(isolated):
    with local() as patient,local() as other:
        signup(patient,"monitor@example.test")
        signup(other,"outside@example.test")
        ok(patient.put("/api/consent/records",json={"granted":True}),204)
        profile=profile_id(patient)
        base=f"/api/workspace/profiles/{profile}"
        observed=(datetime.now(UTC)-timedelta(minutes=3)).isoformat()
        reply=say(patient,"Record my systolic blood pressure and show my upcoming appointments")
        assert any(c["title"]=="No upcoming appointments" for c in reply["assistant"]["cards"])
        fields={"kind":"systolic_pressure","value":"117","unit":"mmHg","observed":observed}
        token=stage(patient,reply,"Review measurement",fields)
        assert click(other,reply["conversation"],token,"confirm").status_code==404
        assert click(patient,reply["conversation"],token,"select").status_code==422
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _: click(patient,reply["conversation"],token,"confirm").status_code,range(2)))
        assert 200 in results and set(results)<={200,409}
        assert ok(click(patient,reply["conversation"],token,"confirm"))["text"]=="Measurement recorded."
        assert len(ok(patient.get(base))["chart"]["tracking"])==1
        trend=say(patient,"Show how my blood pressure has changed",reply["conversation"])["assistant"]
        assert any(c["type"]=="trend" and c["rows"][0][1]==117 for c in trend["cards"])
        transcript=ok(patient.get("/api/conversations/"+reply["conversation"]))
        assert all("117" not in str(row) for row in transcript)
        pair=say(patient,"Record my blood pressure 118/77")
        token=stage(patient,pair,"Review blood pressure",{"systolic":"118","diastolic":"77","observed":observed})
        assert ok(click(patient,pair["conversation"],token,"confirm"))["text"]=="Blood pressure recorded."
        assert sorted(row["value"] for row in ok(patient.get(base))["chart"]["tracking"])==["117","118","77"]

        reminder=say(patient,"Remind me tomorrow")
        due=(datetime.now(UTC)+timedelta(hours=1)).isoformat()
        action=stage(patient,reminder,"Review reminder",{"title":"Fictional reminder","due":due})
        ok(click(patient,reminder["conversation"],action,"cancel"))
        assert click(patient,reminder["conversation"],action,"confirm").status_code==409
        assert ok(patient.get(base+"/reminders"))==[]
        plan=say(patient,"Show my care tasks")
        token=stage(patient,plan,"Review task",{"title":"Fictional check-in","kind":"check_in","due":due,"repeat":"daily"})
        ok(click(patient,plan["conversation"],token,"confirm"))
        series=ok(patient.get(base+"/recurring"))[0]
        run_due(series["next_due"]+300)
        run_due(series["next_due"]+300)
        assert len(ok(patient.get(base+"/tasks")))==2

        family = ok(patient.post("/api/workspace/profiles", json={"name": "Fictional relative", "relationship": "child"}), 201)
        switch = say(patient, "Record my weight and show my family profiles")
        old_action = stage(patient, switch, "Review measurement", {
            "kind": "weight", "value": "60", "unit": "kg", "observed": observed,
        })
        relative = next(card for card in switch["assistant"]["cards"] if card["title"] == "Fictional relative")
        selected = ok(click(patient, switch["conversation"], relative["actions"][0]))
        assert selected["clear_workspace"] is True
        assert click(patient, switch["conversation"], old_action, "confirm").status_code == 409
        assert not ok(patient.get(f"/api/workspace/profiles/{family['id']}"))["chart"]["tracking"]

        second=say(patient,"Record my systolic blood pressure")
        token=stage(patient,second,"Review measurement",fields)
        ok(patient.put("/api/consent/records",json={"granted":False}),204)
        assert click(patient,second["conversation"],token,"confirm").status_code==409
        assert say(other,"Show how my blood glucose has changed",profile=profile)["assistant"]["text"]=="Profile not found."


def test_booking_draft_intake_and_dashboard_sync(isolated):
    provision(OPS["email"],"Fictional operator",OPS["password"])
    with local() as patient,local() as doctor,local() as admin:
        ok(admin.post("/api/login",json=OPS),204)
        signup(doctor,"clinician@example.test","doctor")
        row=professional(doctor)
        attach(doctor,row["revision"])
        ok(review(admin,row["doctor"],row["revision"],"verified"),204)
        signup(patient,"booking@example.test")
        ok(patient.put("/api/consent/records",json={"granted":True}),204)
        profile=profile_id(patient)
        base=f"/api/workspace/profiles/{profile}"
        slot=datetime.now(UTC)+timedelta(days=2)
        ok(doctor.post("/api/care/calendar/availability",json={"starts":slot.isoformat(),"ends":(slot+timedelta(minutes=30)).isoformat(),
                                                          "mode":"phone"}),201)
        directory=say(patient,"Find a doctor near Pune")
        send=stage(patient,directory,"Request a consultation",{"reason":"Fictional consultation","scopes":["intake","tracking"]})
        ok(click(patient,directory["conversation"],send,"confirm"))
        case=ok(patient.get("/api/care"))[0]["id"]
        ok(doctor.put(f"/api/care/{case}/association/accepted",json=C),204)
        booking=say(patient,"Book an appointment")
        confirm=stage(patient,booking,"Review booking")
        result=ok(click(patient,booking["conversation"],confirm,"confirm"))
        assert "Appointment booked" in result["text"] and result["cards"]
        visits=ok(patient.get("/api/workspace"))["visits"]
        assert len(visits)==1 and visits[0]["status"]=="booked"
        direct=say(patient,"I have been having a headache for three days.")
        confirm=stage(patient,direct,"Review symptom details",{"description":"Fictional headache","duration":"three days","severity":"2"})
        intake=ok(click(patient,direct["conversation"],confirm,"confirm"))
        questions=ok(click(patient,direct["conversation"],find(intake,"See follow-up questions")))
        assert any(c["actions"] for c in questions["cards"])
        assert ok(patient.get(base))["chart"]["intake"][0]["duration"]=="three days"
        urgent=say(patient,"I can't breathe and show my appointments")
        assert urgent["assistant"]["kind"]=="emergency" and "112" in urgent["assistant"]["text"]

        followup=say(doctor,"Prepare a follow-up draft")
        token=stage(doctor,followup,"Review private draft",{"kind":"followup","body":"Fictional follow-up review",
                                                        "due":(slot+timedelta(days=1)).isoformat()})
        ok(click(doctor,followup["conversation"],token,"confirm"))
        assert ok(patient.get(f"/api/care/{case}/drafts"))==[]
        review_turn=say(doctor,"Show my clinical drafts")
        decision=stage(doctor,review_turn,"Approve and release")
        ok(click(doctor,review_turn["conversation"],decision,"confirm"))
        approved=ok(patient.get(f"/api/care/{case}/drafts"))
        assert approved[0]["state"]=="approved"
        assert ok(patient.get(base+"/tasks"))[0]["kind"]=="follow_up"
        plans=say(patient,"Show my care plans")
        token=stage(patient,plans,"Acknowledge reviewed item")
        ok(click(patient,plans["conversation"],token,"confirm"))
        assert ok(patient.get(f"/api/care/{case}/drafts"))[0]["acknowledgement"]


def test_guest_chat_attachment_review_and_provider_isolation(isolated,monkeypatch):
    async def provider(messages,tools):
        assert not any("Fictional local symptom" in str(row) or "fixture.png" in str(row) for row in messages)
        return {"content":"General fictional reply.","role":"assistant"}
    monkeypatch.setattr(chat,"generate",provider)
    with local() as guest,local() as outsider:
        ok(guest.post("/api/guest"),204)
        ok(outsider.post("/api/guest"),204)
        path=isolated/"fixture.png"
        make_report(path)
        result=ok(guest.post("/api/conversations/report",files={"file":(path.name,path.read_bytes(),"image/png")}))
        assert result["assistant"]["card_version"]==1
        fields=find(result["assistant"],"Review and save transcription")["fields"]
        confirmed=stage(guest,result,"Review and save transcription",{field["name"]:field["initial"] for field in fields if field["initial"]})
        ok(click(guest,result["conversation"],confirmed,"confirm"))
        rid=ok(guest.get("/api/reports"))[0]["id"]
        assert outsider.get("/api/reports/"+rid).status_code==404
        evidence=say(guest,"Show my latest report",result["conversation"],cloud=True)
        assert any(c["title"]=="fixture.png" for c in evidence["assistant"]["cards"])
        assert say(guest, "Please say hello", cloud=True)["assistant"]["provider"] == "groq"


def test_manual_review_preserves_original_and_requires_explicit_text(isolated,monkeypatch):
    from backend.api import reports

    path=isolated/"fiction.png"
    make_report(path)
    original=path.read_bytes()

    async def unreadable(*_):
        return {"pages":[{"number":1,"lines":[]}],"findings":[],"headings":[],"dates":[],"prescription_entries":[]}
    monkeypatch.setattr(reports,"extract_upload",unreadable)
    with local() as guest:
        ok(guest.post("/api/guest"),204)
        turn=ok(guest.post("/api/conversations/report",files={"file":(path.name,original,"image/png")}))
        assert any(c["title"]=="Manual review needed" for c in turn["assistant"]["cards"])
        confirmation=stage(guest,turn,"Review and save transcription",{"manual_transcription":"Fictional text read from the original."})
        ok(click(guest,turn["conversation"],confirmation,"confirm"))
        report=ok(guest.get("/api/reports"))[0]["id"]
        assert ok(guest.get(f"/api/reports/{report}"))["corrections"]["manual_transcription"]=="Fictional text read from the original."
        assert guest.get(f"/api/reports/{report}/original").content==original


def test_simultaneous_model_contract_and_local_failure(monkeypatch):
    monkeypatch.setattr(config,"PROVIDER","groq")
    monkeypatch.setattr(config,"MODEL","openai/gpt-oss-20b")
    monkeypatch.setattr(config,"GROQ_KEY","mock-public-key")
    monkeypatch.setattr(config,"OLLAMA","http://127.0.0.1:11485")
    monkeypatch.setattr(config,"LOCAL_MEDICAL_MODEL","medgemma2:e4b")
    monkeypatch.setattr(config,"OLLAMA_KEEP_ALIVE",0)
    groq_adapter, ollama_adapter = chat.GroqProvider, chat.OllamaProvider
    calls=[]

    def provider(request):
        body=json.loads(request.content)
        calls.append((str(request.url),body["model"]))
        if request.url.host=="127.0.0.1":
            assert not request.headers.get("Authorization") and "tools" not in body
            assert body["options"]["num_gpu"]==0
            assert body["keep_alive"] == 0
            assert "synthetic private row" in json.dumps(body)
            return httpx.Response(200,json={"done":True,"message":{"content":"0"}})
        assert request.headers.get("Authorization")=="Bearer mock-public-key"
        assert "synthetic private row" not in json.dumps(body)
        return httpx.Response(200,json={"choices":[{"finish_reason":"stop","message":{"content":"General answer"}}]})
    monkeypatch.setattr(chat, "GroqProvider",
                        lambda *args: groq_adapter(*args, transport=httpx.MockTransport(provider)))
    monkeypatch.setattr(chat, "OllamaProvider",
                        lambda *args, **kwargs: ollama_adapter(*args, transport=httpx.MockTransport(provider), **kwargs))
    local_reply=asyncio.run(chat.local_medical([{"role":"user","content":"synthetic private row"}]))
    assert local_reply["content"]=="0"
    assert asyncio.run(chat.generate([{"role":"user","content":"Write a greeting for a healthcare waiting room."}],[]))["content"]=="General answer"
    assert [model for _,model in calls]==["medgemma2:e4b","openai/gpt-oss-20b"]

    def outage(request):
        assert request.url.host=="127.0.0.1"
        raise httpx.ConnectError("synthetic outage",request=request)
    monkeypatch.setattr(chat, "OllamaProvider",
                        lambda *args, **kwargs: ollama_adapter(*args, transport=httpx.MockTransport(outage), **kwargs))
    with pytest.raises(chat.ProviderError,match="Could not reach Ollama"):
        asyncio.run(chat.local_medical([{"role":"user","content":"synthetic private row"}]))


def test_natural_chat_batches_and_session_replay(isolated, monkeypatch):
    from uuid import uuid4
    from backend.api import reports

    extracted = []

    async def transcribe(body, *_):
        extracted.append(body)
        return {
            "pages": [{"number": 1, "lines": [{"text": "HbA1c 5.7 %"}]}],
            "findings": [{"test_name": {"text": "HbA1c"}, "value": {"text": "5.7", "page": 1}, "unit": {"text": "%"}}],
            "prescription_entries": [],
        }

    async def unexpected_cloud(messages, _):
        raise AssertionError(f"Unexpected online request during the private test: {messages[-1]['content']}")

    monkeypatch.setattr(reports, "extract_upload", transcribe)
    monkeypatch.setattr(chat, "generate", unexpected_cloud)
    data = {"batch": uuid4().hex, "text": "Compare these reports"}
    attachments = [("files", ("first.png", b"\x89PNG\r\n\x1a\nfixture one", "image/png")),
                   ("files", ("second.png", b"\x89PNG\r\n\x1a\nfixture two", "application/octet-stream"))]
    with local() as guest, local() as outsider:
        ok(guest.post("/api/guest"), 204)
        ok(outsider.post("/api/guest"), 204)
        first = ok(guest.post("/api/conversations/attachments", data=data, files=attachments))
        assert first["failed_attachments"] == []
        comparison = first["assistant"]["cards"][0]
        assert comparison["title"] == "Printed values across documents"
        assert [row[0] for row in comparison["rows"]] == ["first.png", "second.png"]
        replay = ok(guest.post("/api/conversations/attachments", data=data, files=attachments))
        assert replay["conversation"] == first["conversation"]
        assert len(extracted) == len(ok(guest.get("/api/reports"))) == 2
        assert len(ok(guest.get("/api/conversations/" + first["conversation"]))) == 2
        assert guest.post("/api/conversations/attachments", data={**data, "text": "Changed"}, files=attachments).status_code == 409
        assert outsider.post("/api/conversations/attachments", data={
            **data, "conversation": first["conversation"],
        }, files=attachments).status_code == 404
        clarification = say(guest, "??", first["conversation"])
        assert clarification["assistant"]["kind"] == "privacy"
        turn = say(guest, "What does that mean?", first["conversation"], cloud=True)
        assert any(item["title"] == "first.png" for item in turn["assistant"]["cards"])
        assert say(guest, "My glucose was 145", cloud=True)["assistant"]["kind"] == "private_health"


def test_printed_prescription_literals_require_review():
    from backend.api.reports import render
    from backend.services.documents.contracts import Extraction, Line, Page

    def extract(heading):
        return render(Extraction(sha256="synthetic", pages=(Page(number=1, method="embedded_pdf_text", lines=(
            Line(text=heading), Line(text="1. Tab. Fictional Sample 5 mg once daily"),
            Line(text="Glucose 93 mg/dL"),
        )),)))["prescription_entries"]

    assert extract("Laboratory report") == []
    entries = extract("Printed prescription")
    assert len(entries) == 1
    assert entries[0]["medicine"]["text"] == "Fictional Sample"
    assert entries[0]["strength"]["text"] == "5 mg"
    assert entries[0]["requires_confirmation"]


def test_pressure_reading_and_private_followups_never_offer_online_assistance(isolated, monkeypatch):
    online = []
    local_questions = []

    async def provider(messages, _):
        online.extend(messages)
        return {"role": "assistant", "content": "A fictional healthcare waiting room is open."}

    async def medical(messages, **_):
        local_questions.append(json.loads(messages[-1]["content"])["question"])
        return {"role": "assistant", "content": json.dumps(
            {"explanation": "Feeling tired can have several causes, and a blood pressure reading alone cannot tell you why. "
                            "If you feel well, sit quietly and recheck."}
        )}

    monkeypatch.setattr(chat, "generate", provider)
    monkeypatch.setattr(config, "LOCAL_MEDICAL_MODEL", "medgemma2:e4b")
    monkeypatch.setattr(chat, "local_medical", medical)
    with local() as guest:
        ok(guest.post("/api/guest"), 204)
        first = say(guest, "my bp is 105/57 is this normal?")
        conversation = first["conversation"]
        assert first["assistant"]["kind"] == "private_health"
        assert first["assistant"]["provider"] == "ollama"
        assert "Feeling tired can have several causes" in first["assistant"]["text"]
        assert "sit quietly and recheck." not in first["assistant"]["text"]
        assert first["assistant"]["citations"]
        assert say(guest, "is it normal?", conversation, cloud=True)["assistant"]["kind"] == "private_health"
        assert say(guest, "I feel dizzy", conversation, cloud=True)["assistant"]["kind"] == "private_health"
        assert say(guest, "no symptoms", conversation, cloud=True)["assistant"]["kind"] == "private_health"
        assert len(local_questions) == 2
        glucose = say(guest, "my blood sugar is 345 and hba1c is 9, is this normal?", conversation)
        assert "seek emergency care now" in glucose["assistant"]["text"]
        assert "HbA1c is 9%" in glucose["assistant"]["text"]
        assert glucose["assistant"].get("provider") is None
        followup = say(guest, "??", conversation)
        assert "very high blood sugar" in followup["assistant"]["text"]
        assert "seek emergency care now" in followup["assistant"]["text"]
        assert len(local_questions) == 2
        repeated = say(guest, "now 348 mg/dL", conversation)
        assert "348" in repeated["assistant"]["text"] and repeated["assistant"].get("provider") is None
        assert say(guest, "My pulse is 92", cloud=True)["assistant"]["kind"] == "privacy"
        monkeypatch.setattr(config, "LOCAL_MEDICAL_MODEL", "")
        local_only = say(guest, "Describe a fictional healthcare waiting room", local_only=True, cloud=True)
        assert local_only["assistant"]["kind"] == "abstention"
        assert "On-device generation is unavailable" in local_only["assistant"]["text"]
        assert not online
        assert all("105/57" not in str(row) for row in ok(guest.get("/api/conversations/" + conversation)))
        assert say(guest, "Describe a fictional healthcare waiting room", conversation)["assistant"]["kind"] == "abstention"
        general = say(guest, "Describe a fictional healthcare waiting room")
        assert general["assistant"]["provider"] == "groq"
        assert say(guest, "Hey")["assistant"]["provider"] == "groq"
        assert all("105/57" not in message["content"] and "345" not in message["content"] for message in online)
