from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import json

from fastapi.testclient import TestClient

from backend import config
from backend.database import connect
from backend.main import app
from backend.services.scheduler import run_due
from backend.tests.test_application import BASE, isolated, make_report, turn
from backend.tests.test_workspace import C, PROFILE, ok
from scripts.backup_database import backup, restore
from scripts.configure_admin import provision

OPS = {"email":"local-operator@example.test","password":"Fictional workstation pass 2031."}
SAMPLE = "Fictional account password 2031."


def local():
    return TestClient(app,base_url=BASE,client=("127.0.0.1",50108))


def signup(client, email, role="patient", transfer=False):
    return ok(client.post("/api/register",json={
        "email":email,"password":SAMPLE,"name":"Example "+role,"role":role,"transfer_guest":transfer,
    }),201)


def profile_id(client):
    return ok(client.get("/api/workspace"))["profiles"][0]["id"]


def professional(client):
    return ok(client.put("/api/workspace/professional",json={**PROFILE,"location":"Pune","languages":"Hindi, English",
                                                            "experience":5,"fee":0,"listed":True}))


def attach(client,revision):
    return ok(client.post(f"/api/workspace/professional/{revision}/documents",
                          files={"file":("fixture.pdf",b"%PDF-1.4\n% synthetic credential fixture", "application/pdf")}),201)["id"]


def review(admin, doctor, revision, decision):
    return admin.put(f"/api/admin/doctors/{doctor}/review",json={**C,"revision":revision,"decision":decision,"note":"Fictional review exercise"})


def test_admin_credential_revision_status_and_recovery(isolated):
    provision(OPS["email"],"Fictional operator",OPS["password"])
    with local() as admin, local() as doctor, TestClient(app,base_url=BASE) as outside:
        assert outside.post("/api/login",json=OPS).status_code==401
        ok(admin.post("/api/login",json=OPS),204)
        assert ok(admin.get("/api/session"))["role"]=="admin"
        assert admin.get("/api/workspace").status_code==403
        assert admin.get("/api/reports").status_code==401
        signup(doctor,"doctor@fiction.example","doctor")
        row=professional(doctor)
        key,revision=row["doctor"],row["revision"]
        evidence=attach(doctor,revision)
        assert doctor.get("/api/admin").status_code==403
        assert outside.get(f"/api/workspace/professional/documents/{evidence}").status_code==401
        assert admin.get(f"/api/admin/documents/{evidence}").content.startswith(b"%PDF")
        ok(review(admin,key,revision,"clarification"),204)
        newer=professional(doctor)["revision"]
        assert newer==revision+1
        assert review(admin,key,revision,"verified").status_code==409
        assert review(admin,key,newer,"verified").status_code==422
        attach(doctor,newer)
        ok(review(admin,key,newer,"verified"),204)
        record=ok(admin.get(f"/api/admin/doctors/{key}"))
        assert {item["decision"] for item in record["reviews"]}=={"verified","clarification"}
        assert len(record["versions"])==2
        matches=ok(outside.get("/api/discovery/registered?language=Hindi&location=Pune"))
        assert matches[0]["id"]==key
        assert "registration" not in matches[0]
        code=ok(admin.post(f"/api/admin/accounts/{key}/recovery",json=C))["code"]
        ok(admin.put(f"/api/admin/accounts/{key}/state",json={**C,"active":False}),204)
        assert not ok(doctor.get("/api/session"))["authenticated"]
        assert doctor.post("/api/login",json={"email":"doctor@fiction.example","password":SAMPLE}).status_code==401
        ok(admin.put(f"/api/admin/accounts/{key}/state",json={**C,"active":True}),204)
        assert doctor.post("/api/recovery",json={"email":"doctor@fiction.example","code":code,"password":SAMPLE}).status_code==401
        fresh=ok(admin.post(f"/api/admin/accounts/{key}/recovery",json=C))["code"]
        replacement="Replacement password 2031."
        ok(doctor.post("/api/recovery",json={"email":"doctor@fiction.example","code":fresh,"password":replacement}),204)
        assert doctor.post("/api/recovery",json={"email":"doctor@fiction.example","code":fresh,"password":SAMPLE}).status_code==401
        ok(doctor.post("/api/login",json={"email":"doctor@fiction.example","password":replacement}),204)
        overview=ok(admin.get("/api/admin"))
        assert "account_suspended" in {row["event"] for row in overview["activity"]}
        assert fresh not in json.dumps(overview)


def test_guest_transfer_preserves_review_and_keeps_other_sessions_isolated(isolated):
    with local() as guest, local() as outsider:
        ok(guest.post("/api/guest"),204)
        ok(outsider.post("/api/guest"),204)
        moment=datetime.now(UTC).isoformat()
        ok(guest.post("/api/workspace/guest-tracking",json={"kind":"sleep","value":"7","unit":"hours","observed":moment}),201)
        file=isolated/"fixture.png"; make_report(file)
        temporary=ok(guest.post("/api/reports",files={"file":("fiction.png",file.read_bytes(),"image/png")}),201)
        ok(guest.put("/api/reports/"+temporary["id"],json={**C,"corrections":{"0.value":"94"}}))
        assert outsider.get("/api/reports/"+temporary["id"]).status_code==404
        signup(guest,"owner@fiction.example",transfer=True)
        profile=profile_id(guest)
        chart=ok(guest.get("/api/workspace/profiles/"+profile))["chart"]
        assert chart["tracking"][0]["value"]=="7"
        report=ok(guest.get("/api/reports/"+chart["reports"][0]["id"]))
        assert report["corrections"]["0.value"]=="94"
        assert ok(outsider.get("/api/reports"))==[]
        assert ok(guest.get("/api/conversations"))==[]
        assert ok(guest.get("/api/guest-transfer"))=={"available":False}


def test_case_clarification_booking_close_and_durable_monitoring(isolated):
    provision(OPS["email"],"Fictional operator",OPS["password"])
    with local() as admin, local() as doctor, local() as patient:
        ok(admin.post("/api/login",json=OPS),204)
        signup(doctor,"doctor@fiction.example","doctor")
        row=professional(doctor)
        doc,rev=row["doctor"],row["revision"]
        attach(doctor,rev)
        ok(review(admin,doc,rev,"verified"),204)
        signup(patient,"patient@fiction.example")
        ok(patient.put("/api/consent/records",json={"granted":True}),204)
        profile=profile_id(patient)
        url=f"/api/workspace/profiles/{profile}"
        start=datetime.now(UTC)+timedelta(days=1)
        slot=ok(doctor.post("/api/care/calendar/availability",json={
            "starts":start.isoformat(),"ends":(start+timedelta(minutes=30)).isoformat(),"mode":"phone"}),201)["id"]
        assert ok(patient.get(f"/api/discovery/registered?profile={profile}&mode=phone"))[0]["next_slot"]
        assert ok(patient.get(f"/api/discovery/registered?profile={profile}&max_fee=0"))[0]["id"] == doc
        case=ok(patient.post("/api/care",json={**C,"profile":profile,"doctor":doc,
                      "scopes":["intake","tracking"],"reason":"Fictional case"}),201)["id"]
        base=f"/api/care/{case}"
        ok(doctor.put(base+"/association/clarification",json={**C,"note":"Please clarify timeframe."}),204)
        assert doctor.get(base+"/chart").status_code==403
        ok(patient.put(base+"/association/responded",json={**C,"note":"Two fictional days."}),204)
        ok(doctor.put(base+"/association/accepted",json=C),204)
        with ThreadPoolExecutor(max_workers=2) as executor:
            replies=list(executor.map(lambda _: patient.post("/api/care/calendar/bookings",json={**C,"care":case,"slot":slot}).status_code, range(2)))
        assert sorted(replies)==[201,409]
        intake=ok(patient.post(url+"/intake",json={"description":"Fictional mild discomfort","duration":"Two days","severity":2}),201)["id"]
        ok(patient.put(url+f"/intake/{intake}/answers/timeline",json={"answer":"Resolved yesterday but still present today."}))
        next_step=ok(patient.post(url+f"/intake/{intake}/support"))
        assert "changes" in {prompt["id"] for prompt in next_step["prompts"]}
        ok(patient.post(url+f"/intake/{intake}/handoff",json={**C,"care":case}),204)
        assert ok(doctor.get(base+"/chart"))["chart"]["intake"][0]["answers"]["timeline"].startswith("Resolved")
        assert ok(turn(patient,"सांस नहीं आ रही",language="hi"))["assistant"]["kind"]=="emergency"
        task=ok(patient.post(url+"/tasks",json={"title":"Check-in after visit","kind":"check_in","due":start.isoformat()}),201)["id"]
        run_due(int(start.timestamp())+1)
        assert sum("care task is due" in row["body"] for row in ok(patient.get("/api/workspace/notifications")))==1
        run_due(int(start.timestamp())+1)
        assert sum("care task is due" in row["body"] for row in ok(patient.get("/api/workspace/notifications")))==1
        ok(patient.put(url+f"/tasks/{task}/outcome",json={**C,"outcome":"worse"}),204)
        assert ok(doctor.get(base+"/timeline"))["tasks"][0]["outcome"]=="worse"
        draft=ok(doctor.post(base+"/drafts",json={"kind":"summary","body":"Doctor-authored fictional summary."}),201)["id"]
        clinical=f"/api/care/clinical/{draft}"
        assert ok(patient.get(base+"/drafts"))==[]
        ok(doctor.put(clinical,json={"revision":1,"kind":"summary","body":"Corrected fictional summary."}),204)
        assert doctor.put(clinical+"/review",json={**C,"revision":1,"state":"approved"}).status_code==409
        ok(doctor.put(clinical+"/review",json={**C,"revision":2,"state":"approved"}),204)
        assert len(ok(doctor.get(clinical+"/history")))==3
        ok(patient.put(clinical+"/acknowledge",json=C),204)
        ok(doctor.put(base+"/association/closed",json=C),204)
        assert doctor.get(base+"/timeline").status_code==403
        assert ok(patient.get(base+"/drafts"))[0]["acknowledgement"]
        history=ok(patient.get(base+"/history"))
        assert {"clarification","responded","intake_handoff","closed"}.issubset({row["event"] for row in history})
        export=ok(patient.get(url+"/export"))
        assert any(row["origin"]=="clinician_reviewed" for row in export["timeline"])
        assert any(row["source"]=="care_task" and row["text"]=="worse" for row in export["timeline"])
        assert export["intake_answers"][0]["entry"] == intake


def test_backup_restore_and_owner_only_erase(isolated):
    with local() as patient, local() as outsider:
        signup(patient,"patient@fiction.example")
        signup(outsider,"outsider@fiction.example")
        ok(patient.put("/api/consent/records",json={"granted":True}),204)
        url="/api/workspace/profiles/"+profile_id(patient)
        note=ok(patient.post(url+"/timeline/notes",json={"body":"Fictional timeline note"}),201)["id"]
        assert outsider.get(url+"/export").status_code==404
        ok(patient.put(url+"/timeline/notes/"+note,json={"body":"Updated timeline note"}),204)
        path=backup(isolated/"snapshot.sqlite3")
        before=ok(patient.get(url+"/export"))
        ok(patient.request("DELETE",url+"/data",json={**C,"password":SAMPLE}),204)
        assert ok(patient.get(url+"/timeline"))==[]
        restore(path,isolated/"safety.sqlite3")
        assert not ok(patient.get("/api/session"))["authenticated"]
        ok(patient.post("/api/login",json={"email":"patient@fiction.example","password":SAMPLE}),204)
        assert ok(patient.get(url+"/export"))["timeline"]==before["timeline"]
        with connect() as db:
            assert db.execute("PRAGMA quick_check").fetchone()[0]=="ok"
