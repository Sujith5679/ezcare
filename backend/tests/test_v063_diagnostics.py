"""Focused regressions for the P2.1 state, question and evidence bottlenecks."""

import asyncio

from backend.agents import clinical_conversation as clinical
from backend.agents.clinical_state import Episode, Observation, add_question, merge
from backend.rag.reference_cards import clinical_references
from backend.rag.retrieval import claim_applicable, clinical_terms


def test_model_cannot_split_related_symptoms_and_an_explicit_switch_still_resets():
    before = Episode(subject="self", started=1, updated=1, observations=[
        Observation(dimension="symptom", value="dry cough", status="reported", turn=1, at=1),
    ])
    state = {"proposal": clinical.Proposal(i="clinical", new=True, f=[{"k": "symptom", "v": "stuffy nose"}]),
             "previous": before, "text": "My nose is also stuffy.", "profile": None, "turn": 2, "at": 2}
    assert clinical.reconcile(state)["episode"].started == 1
    state.update(text="A different problem is my stuffy nose.")
    assert clinical.reconcile(state)["episode"].started == 2


def test_literal_correction_and_independent_negation_are_retained():
    episode = Episode(subject="self", started=1, updated=1)
    assert add_question(episode, "duration", "How long have you had the symptoms?", 1)
    merge(episode, "Five days.", [], 2, 2)
    merge(episode, "Actually, three days. No fever, but I do have a cough.",
          [clinical.Fragment(k="associated", v="fever"), clinical.Fragment(k="symptom", v="cough")], 3, 3)
    assert [(item.value, item.status) for item in episode.observations] == [
        ("Five days.", "contradicted"), ("fever", "negative"), ("cough", "reported"), ("three days", "corrected")]


def test_reported_drug_and_queried_drug_have_distinct_status():
    episode = Episode(subject="self", started=1, updated=1)
    text = "I took sertraline. Can I add ibuprofen?"
    fragments = clinical.verified_fragments(text, [clinical.Fragment(k="medication", v="sertraline")], medication=True)
    merge(episode, text, fragments, 1, 1)
    assert {(item.value, item.status) for item in episode.current() if item.dimension == "medication"} == {
        ("sertraline", "reported"), ("ibuprofen", "mentioned")}
    assert any(item.value == "I took sertraline" and item.dimension == "medication_taken" for item in episode.current())
    assert add_question(episode, "medication_timing", "When did you take sertraline?", 1)
    merge(episode, "Around nine in the evening.", [], 2, 2)
    assert episode.current()[-1].dimension == "medication_timing"
    assert episode.current()[-1].question_turn == 1


def test_related_surface_question_is_rejected_without_suppressing_distinct_warning():
    episode = Episode(subject="self", started=1, updated=1)
    assert add_question(episode, "warning", "Have you had any fever?", 1)
    assert not add_question(episode, "associated", "Have you noticed a fever?", 2)
    assert add_question(episode, "warning", "Are you short of breath at rest?", 2)


def test_unclear_intent_with_verified_health_features_reaches_the_clinical_path():
    proposal = clinical.Proposal(i="unclear", q="How long has this been going on?", p="sinusitis",
                                 f=[{"k": "symptom", "v": "nose is blocked"}, {"k": "associated", "v": "facial pressure"}])
    assert clinical.reconcile_intent(proposal, "My nose is blocked and I have facial pressure.").i == "clinical"
    assert clinical.reconcile_intent(proposal, "Please describe lunar craters.").i == "unclear"


def test_evidence_uses_full_literal_symptom_and_requires_entire_condition_anchor(monkeypatch):
    text = "I have heartburn and sour liquid comes back into my mouth."
    fragments = clinical.verified_fragments(text, [clinical.Fragment(k="symptom", v=word) for word in ("heartburn", "sour liquid")])
    assert [item.v for item in fragments] == ["heartburn", "sour liquid comes back into my mouth"]
    assert clinical.verified_fragments("The drink was a sour liquid.", [clinical.Fragment(k="symptom", v="regurgitation")]) == []
    episode = Episode(subject="self", started=1, updated=1)
    merge(episode, text, fragments, 1, 1)

    async def retrieve(*args, **kwargs):
        return clinical_references("acid reflux"), "reviewed_reference"

    monkeypatch.setattr(clinical, "aeducation", retrieve)
    proposal = clinical.Proposal(i="clinical", p="acid reflux")
    matches, _ = asyncio.run(clinical.evidence_for(proposal, episode))
    assert len(matches) == 1 and matches[0][0] == "acid reflux"
    assert not claim_applicable({"title": "Migrainous infarction: a systematic review", "kind": "systematic review"},
                                clinical_terms("lacunar infarction"), ())
