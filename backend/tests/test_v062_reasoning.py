"""P2 engineering regressions using authorized fictional fixtures only."""

import asyncio
from uuid import uuid4

import pytest

from backend.agents import clinical_conversation as clinical
from backend.agents.clinical_state import Episode, Observation, add_question, merge
from backend.providers import chat
from backend.rag.retrieval import education
from backend.tests.test_application import isolated, signup, turn
from backend.tests.test_final_hardening import report_pdf
from backend.tests.test_product_v03 import local
from backend.tests.test_v061_p1 import stored, wire
from backend.tests.test_workspace import ok


def test_short_time_reports_keep_their_meaning_and_turn_links():
    episode = Episode(subject="self", started=1, updated=1)
    assert add_question(episode, "severity", "How severe is the pressure?", 1)
    merge(episode, "Two days.", [], 2, 2)
    assert episode.observations[0].dimension == "duration"
    assert episode.observations[0].question_turn is None
    assert episode.questions[0].status == "unanswered"
    assert add_question(episode, "onset", "When did the pressure begin?", 2)
    merge(episode, "Yes", [], 3, 3)
    assert episode.questions[1].status == "unanswered"
    linked = Episode(subject="self", started=1, updated=1)
    assert add_question(linked, "duration", "How long has this been happening?", 1)
    merge(linked, "तीन दिन से।", [], 2, 2)
    assert linked.observations[0].question_turn == 1
    assert linked.questions[0].status == "answered"


def test_near_duplicate_with_changed_model_dimension_is_rejected():
    episode = Episode(subject="self", started=1, updated=1)
    assert add_question(episode, "symptom", "Is your back pain severe or radiating?", 1)
    assert not add_question(episode, "severity", "Is your back pain severe or radiating to other areas?", 2)
    assert add_question(episode, "onset", "When did the back pain begin?", 2)


def test_generic_followup_keeps_episode_despite_model_echo_and_topic_flag():
    episode = Episode(subject="self", started=1, updated=1, observations=[
        Observation(dimension="symptom", value="blocked nose", status="reported", turn=1, at=1),
    ])
    request = {"proposal": clinical.Proposal(i="clinical", new=True, f=[{"k": "symptom", "v": "blocked nose"}]),
               "previous": episode, "text": "What else would you need to know?", "profile": None, "turn": 2, "at": 2}
    after = clinical.reconcile(request)["episode"]
    assert after.started == 1 and [item.value for item in after.current()] == ["blocked nose"]
    fragments = clinical.verified_fragments("I feel tired but no chest pain.", [
        clinical.Fragment(k="symptom", v="fatigue"), clinical.Fragment(k="symptom", v="cough")])
    assert [(item.k, item.v) for item in fragments] == [("symptom", "tired"), ("associated", "no chest pain")]
    assert clinical.question_dimension("How long have you noticed this?", "associated") == "duration"
    paraphrases = clinical.verified_fragments("My nose is blocked and I have pressure in my cheeks.", [
        clinical.Fragment(k="symptom", v="blocked nose"), clinical.Fragment(k="associated", v="pressure in cheeks")])
    assert [item.v for item in paraphrases] == ["nose is blocked", "pressure in my cheeks"]
    assert not clinical.checked_question(clinical.Proposal(i="clinical", q="Could this be a sinus infection or allergies?"), after, 3)
    medicine = Episode(subject="self", started=1, updated=1)
    merge(medicine, "Should I take two tonight?", [clinical.Fragment(k="medication", v="take two tonight")], 1, 1)
    assert not medicine.observations


def test_chart_followup_starts_private_episode_and_checks_consent(isolated, monkeypatch):
    sent = wire(monkeypatch, iter([]))
    with local() as client:
        ok(signup(client), 201)
        ok(client.put("/api/consent/records", json={"granted": True}), 204)
        profile = ok(client.get("/api/workspace"))["profiles"][0]["id"]
        ok(client.post(f"/api/workspace/profiles/{profile}/records/history",
                       json={"title": "Fictional migraine history", "note": "Historical example."}), 201)
        first = ok(turn(client, "What health problems have I been facing recently?"))
        assert "Fictional migraine history" in first["assistant"]["text"]
        answer = ok(turn(client, "What else would you need to know to help me figure out what to do?",
                         conversation=first["conversation"]))
        assert answer["assistant"]["kind"] == "private_health"
        episode = stored(first["conversation"])["_context"]["episode"]
        assert episode["profile"] == profile and episode["questions"][0]["dimension"] == "symptom"
        ok(client.put("/api/consent/records", json={"granted": False}), 204)
        assert "_context" not in stored(first["conversation"])
    assert sent == []


def test_nonhealth_control_with_erroneous_model_education_label(isolated, monkeypatch):
    sent = wire(monkeypatch, iter([{"i": "education", "p": "planetary science"}]))
    with local() as client:
        ok(client.post("/api/guest"), 204)
        reply = ok(turn(client, "Why does the Moon have craters?"))["assistant"]
        assert reply["kind"] == "scope"
    assert len(sent) == 1
    assert not clinical.clearly_unrelated("Why do I have craters in my skin?", personal=False)
    assert not clinical.clearly_unrelated("What are the radiation risks of spaceflight?", personal=False)


def test_claim_checks_distinct_findings_opposition_and_population(monkeypatch):
    episode = Episode(subject="self", started=1, updated=1, observations=[
        Observation(dimension="symptom", value="blocked nose", status="reported", turn=1, at=1),
        Observation(dimension="associated", value="pressure in my cheeks", status="reported", turn=1, at=1),
    ])
    proposal = clinical.Proposal(i="clinical", p="sinusitis")
    sources, _ = education("sinusitis congestion facepressure", claim_topic="sinusitis", patient_facing=True,
                           allow_models=False)
    assert sources and sources[0]["publisher"] == "MedlinePlus Medical Encyclopedia"
    child_sources, _ = education("urinary tract infection dysuria frequency", claim_topic="urinary tract infection",
                                 patient_facing=True, population=("child",), allow_models=False)
    assert all(item.get("population") != "adult" for item in child_sources)

    async def single_feature(*_args, **_kwargs):
        return [{"excerpt": "Sinusitis can cause congestion."}], "reviewed"

    async def opposing(*_args, **_kwargs):
        return [sources[0], {"excerpt": "Sinusitis is not associated with congestion and facial pressure."}], "reviewed"

    async def supported(*_args, **_kwargs):
        return sources[:1], "reviewed"

    for lookup, expected in ((single_feature, False), (opposing, False), (supported, True)):
        monkeypatch.setattr(clinical, "aeducation", lookup)
        assert bool(asyncio.run(clinical.evidence_for(proposal, episode))[0]) == expected


def test_local_admission_does_not_invoke_gateway_for_overlap_and_recovers_on_cancel(monkeypatch):
    class Gateway:
        async def invoke(self, *_args, **_kwargs):
            started.set()
            await asyncio.sleep(60)

    async def run():
        task = asyncio.create_task(chat.invoke(None, True))
        await started.wait()
        with pytest.raises(chat.LocalBusy):
            await chat.invoke(None, True)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert chat._local_active == 0

    started = asyncio.Event()
    monkeypatch.setattr(chat, "gateway", Gateway)
    monkeypatch.setattr(chat.config, "OLLAMA_PRIVATE_CONCURRENCY", 1)
    asyncio.run(run())


def test_lab_explanation_preserves_literal_review_and_only_matching_history(isolated, monkeypatch):
    sent = wire(monkeypatch, iter([{"explanation": "The test reflects glucose over roughly three months."}]))
    pdf = report_pdf(("FICTIONAL HEALTH CHECKUP", "Test              Result       Unit     Reference range",
                      "HbA1c             5.4          %        4.0-5.6"))
    with local() as client:
        ok(signup(client), 201)
        ok(client.put("/api/consent/records", json={"granted": True}), 204)
        profile = ok(client.get("/api/workspace"))["profiles"][0]["id"]
        for label in ("Fictional diabetes entry", "Fictional unrelated ankle injury"):
            ok(client.post(f"/api/workspace/profiles/{profile}/records/history", json={"title": label, "note": "Example"}), 201)
        initial = ok(client.post("/api/conversations/attachments", data={"batch": uuid4().hex, "text": "Review this report."},
                                 files={"files": ("fictional.pdf", pdf, "application/pdf")}))
        record = ok(client.get("/api/reports"))[0]["id"]
        ok(client.put(f"/api/reports/{record}", json={"confirmed": True, "corrections": {}}))
        response = ok(turn(client, "Explain HbA1c in this report with my medical history.",
                           conversation=initial["conversation"], profile=profile))["assistant"]
        cards = {item["title"]: item for item in response["cards"]}
        assert cards["Requested report parameter"]["rows"][0] == ["HbA1c", "5.4", "%", "4.0-5.6", "", None, 1,
                                                                     "Transcription reviewed"]
        assert cards["Related entries on file"]["rows"][0][0] == "Fictional diabetes entry"
        assert "ankle injury" not in str(cards)
    assert sent and "diabetes entry" not in str(sent)
