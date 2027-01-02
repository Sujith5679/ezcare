"""Fictional regressions for medication events, corrections and question meaning."""

import asyncio

import pytest

from backend.agents import clinical_conversation as clinical
from backend.agents.clinical_state import Episode, Observation, add_question, equivalent_question, merge, reported_consumption
from backend.providers import chat


def episode():
    return Episode(subject="self", started=1, updated=1, medication=True)


@pytest.mark.parametrize("phrase", ["When did you take your dose?", "What was the timing for the tablet?",
                                    "How many tablets did you take?", "What dose of naproxen was it?",
                                    "Have you taken any other medications recently?"])
def test_a_named_medicine_does_not_ground_dose_questions(phrase):
    state = episode()
    text = "My shoulder hurts. Can I add naproxen?"
    merge(state, text, clinical.verified_fragments(text, (), medication=True), 1, 1)
    assert [(item.value, item.status) for item in state.current()] == [("naproxen", "mentioned")]
    proposal = clinical.Proposal(i="medicine", q=phrase, d="medication")
    assert not clinical.checked_question(proposal, state, 2)
    answer = asyncio.run(clinical.clinical_reply({"proposal": proposal, "episode": state, "turn": 2}, "en"))
    assert answer["text"] == clinical.MEDICATION_TAKEN_CHECK["en"]


def test_timing_only_attaches_to_an_asserted_event_for_the_same_medicine():
    state = episode()
    text = "I took sertraline. Could I add naproxen?"
    fragments = clinical.verified_fragments(text, [clinical.Fragment(k="medication", v="sertraline")], medication=True)
    merge(state, text, fragments, 1, 1)
    assert reported_consumption("If I took sertraline, what now?", {"sertraline"}) == []
    assert reported_consumption("I took two pills, or maybe one.") == []
    assert not clinical.checked_question(clinical.Proposal(i="medicine", q="When did you take naproxen?"), state, 2)
    q = clinical.Proposal(i="medicine", q="When did you take sertraline?", d="medication_timing")
    assert clinical.checked_question(q, state, 2)
    assert not clinical.checked_question(clinical.Proposal(i="medicine", q="Did you take the 50 mg tablet at 6 pm?"), state, 2)
    merge(state, "Around nine in the evening.", [], 3, 3)
    assert [(item.value, item.question_turn) for item in state.current() if item.dimension == "medication_timing"] == [
        ("Around nine in the evening.", 2)]


def test_a_legacy_question_does_not_turn_a_clock_answer_into_an_administered_dose():
    state = episode()
    state.observations.append(Observation(dimension="medication", value="naproxen", status="mentioned", at=1, turn=1))
    assert add_question(state, "medication_timing", "When did you take naproxen?", 1)
    merge(state, "At 8 pm.", [clinical.Fragment(k="medication_timing", v="At 8 pm")], 2, 2)
    assert not any(item.dimension == "medication_timing" for item in state.current())
    assert state.pending(2)


def test_correction_drops_only_the_old_timing_and_keeps_the_symptom_and_negative():
    state = Episode(subject="self", started=1, updated=1)
    merge(state, "My cough has been dry for five days.",
          [clinical.Fragment(k="symptom", v="cough has been dry for five days")], 1, 1)
    text = "Actually, three days. I have a sore throat, without fever."
    merge(state, text, clinical.verified_fragments(text, [clinical.Fragment(k="symptom", v="sore throat")]), 2, 2)
    assert {item.value for item in state.current()} == {"cough has been dry", "three days", "sore throat", "without fever"}
    assert any(item.value == "for five days" and item.status == "contradicted" for item in state.observations)
    assert any(item.value == "without fever" and item.status == "negative" for item in state.current())
    assert not clinical.checked_question(clinical.Proposal(i="clinical", q="When did this first start?"), state, 3)
    assert not clinical.start(state, "This is about my father. He also has a cough.", None, 3, 3).current()


def test_semantic_repeat_allows_a_distinct_warning_question():
    assert equivalent_question("Did you take any medicine for the cough?", "Have you tried any medication for the cough or sore throat?")
    assert equivalent_question("Have you taken naproxen before today?", "Did you take naproxen before today?")
    assert not equivalent_question("Did you take naproxen before today?", "Did you take sertraline before today?")
    assert equivalent_question("Were you taking any medications for these symptoms prior to them occurring?",
                               "Were you taking any medications for these symptoms before they occurred?")
    assert equivalent_question("Have you noticed any other symptoms accompanying the cough?",
                               "Have you noticed any other symptoms accompanying the sore throat?")
    assert not equivalent_question("Are you short of breath at rest?", "Did you faint today?")


def test_typed_deadline_remains_a_local_failure(monkeypatch):
    async def timeout(*args, **kwargs):
        raise chat.ProviderError("Fictional provider deadline", chat.ErrorCode.PROVIDER_TIMEOUT)

    monkeypatch.setattr(chat, "local_medical", timeout)
    result = asyncio.run(clinical.interpret({"previous": None, "text": "My shoulder aches.", "language": "en"}))
    assert result == {"proposal": None, "outcome": "local_timeout"}
