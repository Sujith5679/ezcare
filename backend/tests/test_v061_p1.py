"""Fictional development regressions. No reserved evaluation cases are used."""

import asyncio
import json

import httpx
import pytest

from backend import config
from backend.agents import clinical_conversation as clinical
from backend.agents.clinical_state import Episode, Observation
from backend.database import connect
from backend.providers import chat
from backend.tests.test_application import isolated, signup, turn
from backend.tests.test_product_v03 import local
from backend.tests.test_workspace import ok


def wire(monkeypatch, answers):
    sent = []
    real = chat.OllamaProvider

    def complete(request):
        payload = json.loads(request.content)
        sent.append(payload)
        response = next(answers)
        return httpx.Response(200, json={"done": True, "message": {
            "role": "assistant", "content": json.dumps(response, ensure_ascii=False),
        }})

    def reject_online(*_args, **_kwargs):
        pytest.fail("A private clinical request reached a cloud provider.")

    monkeypatch.setattr(config, "LOCAL_MEDICAL_MODEL", "p1-fictional")
    monkeypatch.setattr(config, "GROQ_KEY", "fixture-only")
    monkeypatch.setattr(chat, "GroqProvider", reject_online)
    monkeypatch.setattr(chat, "OllamaProvider", lambda *args, **kwargs: real(
        *args, **kwargs, transport=httpx.MockTransport(complete)))
    return sent


def stored(conversation):
    with connect() as db:
        row = db.execute("""SELECT metadata FROM messages WHERE conversation=? AND role='assistant'
                             ORDER BY id DESC LIMIT 1""", (conversation,)).fetchone()
    return json.loads(row["metadata"])


def test_literal_state_keeps_a_short_answer_and_correction_without_repeating(isolated, monkeypatch):
    sent = wire(monkeypatch, iter([
        {"i": "clinical", "f": [{"k": "symptom", "v": "room spinns"}, {"k": "trigger", "v": "turn over"}],
         "d": "duration", "q": "How long has this been happening?"},
        {"i": "clinical", "f": [{"k": "duration", "v": "Two days"}, {"k": "associated", "v": "chest pain"}],
         "d": "associated", "q": "Have you also felt sick?"},
        {"i": "clinical", "f": [{"k": "duration", "v": "four days"}, {"k": "associated", "v": "fever"}],
         "d": "associated", "q": "Have you also felt sick?"},
    ]))
    with local() as guest:
        ok(guest.post("/api/guest"), 204)
        first = ok(turn(guest, "The room spinns whenever I turn over."))
        key = first["conversation"]
        assert first["assistant"]["text"] == "How long has this been happening?"
        follow = ok(turn(guest, "Two days", conversation=key))
        assert follow["assistant"]["text"] == "Have you also felt sick?"
        correction = ok(turn(guest, "Actually, four days. No fever.", conversation=key))
        assert "Have you also felt sick?" not in correction["assistant"]["text"]
        data = stored(key)
        assert data["_private"]
        state = data["_context"]["episode"]
        observations = {(row["value"], row["status"], row["turn"]) for row in state["observations"]}
        assert ("room spinns", "reported", 1) in observations
        assert ("Two days", "contradicted", 2) in observations
        assert ("four days", "corrected", 3) in observations
        assert ("fever", "negative", 3) in observations
        assert not any("chest pain" in row[0] for row in observations)
        assert state["questions"][0]["status"] == "answered"
        assert state["questions"][1]["status"] == "answered"
        assert len(sent) == 3
        second = json.loads(sent[1]["messages"][-1]["content"])
        assert ["symptom", "room spinns", "reported"] in second["observed"]


@pytest.mark.parametrize(("prompt", "language", "question"), [
    ("पेशाब करते वक्त चुभन हो रही है।", "hi", "यह चुभन कब शुरू हुई?"),
    ("சாப்பிடும்போது எனக்கு நெஞ்செரிச்சல் வருகிறது.", "ta", "இந்த உணர்வு எப்போது ஆரம்பித்தது?"),
    ("Whenever I use the loo it stigns", "en", "Does the stinging happen every time?"),
])
def test_semantic_clinical_route_with_no_english_medical_gate(isolated, monkeypatch, prompt, language, question):
    sent = wire(monkeypatch, iter([{"i": "clinical", "f": [], "d": "onset", "q": question}]))
    with local() as guest:
        ok(guest.post("/api/guest"), 204)
        result = ok(turn(guest, prompt, language=language))
        assert result["assistant"]["text"] == question
        assert result["assistant"]["kind"] == "private_health"
    assert (clinical.LANGUAGE[language] + ".") in sent[0]["messages"][0]["content"]


def test_an_affirmed_warning_question_interrupts_before_the_next_call(isolated, monkeypatch):
    sent = wire(monkeypatch, iter([{"i": "clinical", "f": [{"k": "symptom", "v": "Odd feeling"}],
                                   "d": "warning", "q": "Are you having crushing chest pain?"}]))
    with local() as guest:
        ok(guest.post("/api/guest"), 204)
        first = ok(turn(guest, "Odd feeling in my chest."))
        rescue = ok(turn(guest, "Yes", conversation=first["conversation"]))
        assert rescue["assistant"]["kind"] == "emergency" and "112" in rescue["assistant"]["text"]
    assert len(sent) == 1


def test_subject_change_drops_the_other_persons_symptoms(isolated, monkeypatch):
    sent = wire(monkeypatch, iter([
        {"i": "clinical", "f": [{"k": "symptom", "v": "red spots"}], "d": "onset", "q": "When did the spots start?"},
        {"i": "clinical", "f": [{"k": "symptom", "v": "ear hurts"}], "d": "associated", "q": "Is hearing different?"},
    ]))
    with local() as guest:
        ok(guest.post("/api/guest"), 204)
        first = ok(turn(guest, "My daughter has red spots on her arms."))
        result = ok(turn(guest, "This is about me. My ear hurts now.", conversation=first["conversation"]))
    state = stored(result["conversation"])["_context"]["episode"]
    assert state["subject"] == "self"
    assert not any(row["value"] == "red spots" for row in state["observations"])
    assert "red spots" not in sent[1]["messages"][-1]["content"]


def test_semantic_history_releases_only_authorized_chart(isolated, monkeypatch):
    sent = wire(monkeypatch, iter([{"i": "history"}, {"i": "history"}]))
    with local() as patient, local() as outsider:
        ok(signup(patient), 201)
        ok(signup(outsider), 201)
        ok(patient.put("/api/consent/records", json={"granted": True}), 204)
        profile = ok(patient.get("/api/workspace"))["profiles"][0]["id"]
        ok(patient.post(f"/api/workspace/profiles/{profile}/records/history",
                        json={"title": "Fictional migraine history", "note": "Reviewed local example."}), 201)
        question = "Summarize my earlier health problems in a sentence."
        own = ok(turn(patient, question))["assistant"]
        missing = ok(turn(outsider, question, profile=profile))["assistant"]
        assert "Fictional migraine history" in own["text"]
        assert "Fictional migraine history" not in missing["text"]
    assert all("Fictional migraine history" not in json.dumps(payload) for payload in sent)


def test_unrelated_utterance_stays_scoped_and_outage_does_not_classify_by_keyword(isolated, monkeypatch):
    sent = wire(monkeypatch, iter([{"i": "other"}]))
    with local() as guest:
        ok(guest.post("/api/guest"), 204)
        assert ok(turn(guest, "Why does Mercury have craters?"))["assistant"]["kind"] == "scope"
        monkeypatch.setattr(config, "LOCAL_MEDICAL_MODEL", "")
        reply = ok(turn(guest, "Something stigns whenever I go to the loo."))["assistant"]
        assert reply["kind"] == "clarification"
    assert len(sent) == 1


def test_differential_includes_a_source_only_if_it_supports_the_observation(monkeypatch):
    episode = Episode(subject="self", started=1, updated=1, observations=[
        Observation(dimension="symptom", value="blocked nose", status="reported", turn=1, at=1),
        Observation(dimension="associated", value="cheek pressure", status="reported", turn=1, at=1),
    ])
    proposal = clinical.Proposal(i="clinical", p="sinusitis")
    state = {"episode": episode, "proposal": proposal, "turn": 2}

    async def relevant(*_args, **_kwargs):
        return [{"excerpt": "Sinusitis can cause cheek pressure and a blocked nose."}], "reviewed"

    async def irrelevant(*_args, **_kwargs):
        return [{"excerpt": "Headaches sometimes affect school concentration."}], "reviewed"

    monkeypatch.setattr(clinical, "aeducation", relevant)
    answer = asyncio.run(clinical.clinical_reply(state, "en"))
    assert "One possibility" in answer["text"] and len(answer["citations"]) == 1
    monkeypatch.setattr(clinical, "aeducation", irrelevant)
    answer = asyncio.run(clinical.clinical_reply(state, "en"))
    assert "sinusitis" not in answer["text"] and "citations" not in answer
