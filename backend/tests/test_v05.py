import asyncio
import io
import json
import wave
from types import SimpleNamespace

from backend.agents import care_chat, workflow
from backend.api import chat as chat_api
from backend.rag.retrieval import opposing_pair
from backend.tests.test_application import isolated
from backend.tests.test_product_v03 import local


def test_clause_order_is_preserved_and_declined_actions_are_skipped(monkeypatch):
    async def planner(text, *_):
        assert text == "Which consultation is on my calendar?"
        return [SimpleNamespace(intent="appointments", entities={})]

    monkeypatch.setattr(care_chat, "propose", planner)
    state = {"actor": SimpleNamespace(role="patient"), "profile": None, "language": "en"}
    result = asyncio.run(care_chat.classify_node({
        **state, "text": "Show my reports; Which consultation is on my calendar?; Don't cancel my appointment.",
    }))
    assert [step[0] for step in result["steps"]] == ["report", "appointments"]
    assert asyncio.run(care_chat.classify_node({
        **state, "text": "Thanks!", "previous": {"intent": "directory", "params": {"location": "Delhi"}},
    })) == {"steps": []}


def test_decimal_claims_and_negation_are_compared_in_scope():
    source = {"document": "a", "excerpt": "The fictional value 0.5 is reported in the panel."}
    opposite = {"document": "b", "excerpt": "The fictional value 0.5 isn't reported in the panel."}
    assert opposing_pair([source, opposite], {"fictional"}) == [source, opposite]
    different = {**opposite, "excerpt": opposite["excerpt"].replace("0.5", "1.5")}
    assert not opposing_pair([source, different], {"fictional"})
    qualified = {**source, "excerpt": "The fictional value 0.5 is reported in the panel for adults."}
    assert not opposing_pair([qualified, opposite], {"fictional"})
    assert not opposing_pair([source, {**opposite, "document": "a"}], {"fictional"})


def test_medical_model_only_selects_literal_source_claims(monkeypatch):
    source = {"excerpt": "The fictional marker was recorded in the test panel. It was measured twice."}

    async def retrieve(*_, **__):
        return [source], "hybrid"

    async def completion(*_, **__):
        return {"content": '{"indices":[0]}'}

    monkeypatch.setattr(workflow, "aeducation", retrieve)
    monkeypatch.setattr(workflow.chat, "local_medical", completion)
    monkeypatch.setattr(workflow.chat, "medical_model", lambda: "test-medgemma")
    reply = asyncio.run(workflow.grounded("What is the fictional marker?", "education", synthesize=True))
    assert reply["provider"] == "ollama"
    assert len(reply["source_claims"]) == 1
    assert reply["source_claims"][0]["text"] in source["excerpt"]

    async def insufficient(*_, **__):
        return {"content": '{"indices":[]}'}

    monkeypatch.setattr(workflow.chat, "local_medical", insufficient)
    reply = asyncio.run(workflow.grounded("What is the fictional marker?", "education", synthesize=True))
    assert reply["kind"] == "abstention"
    assert not reply.get("source_claims")


def test_dictation_requires_a_session_and_bounds_the_audio(isolated, monkeypatch):
    output = io.BytesIO()
    with wave.open(output, "wb") as recording:
        recording.setparams((1, 2, 16_000, 0, "NONE", "not compressed"))
        recording.writeframes(bytes(2048))
    wav = output.getvalue()
    heard = []

    def recognize(data, language):
        heard.append((bytes(data), language))
        return "Open my report" if language == "en" else None

    monkeypatch.setattr(chat_api, "windows_dictation", recognize)
    with local() as client:
        route = "/api/conversations/dictation?language="
        headers = {"Content-Type": "audio/wav"}
        assert client.post(route + "en", content=wav, headers=headers).status_code == 401
        assert client.post("/api/guest").status_code == 204
        assert client.post(route + "en", content=wav[:70], headers=headers).status_code == 422
        assert client.post(route + "en", content=bytes(chat_api.MAX_WAV + 1), headers=headers).status_code == 413
        assert not heard
        assert client.post(route + "ta", content=wav, headers=headers).status_code == 503
        reply = client.post(route + "en", content=wav, headers=headers)
        assert reply.json() == {"text": "Open my report"}
        assert reply.headers["cache-control"] == "no-store"
        assert client.get("/api/conversations").json() == []


def test_stream_emits_recoverable_error_without_exception_text(isolated, monkeypatch):
    failure_text = "fictional-private-data-in-exception"

    async def broken(*_, **__):
        raise RuntimeError(failure_text)

    monkeypatch.setattr(chat_api, "converse", broken)
    with local() as client:
        assert client.post("/api/guest").status_code == 204
        result = client.post("/api/conversations/message", json={"text": "Open my reports"},
                             headers={"Accept": "application/x-ndjson"})
        assert json.loads(result.text.splitlines()[-1])["status"] == 500
        assert failure_text not in result.text
        assert client.get("/api/conversations").json() == []


def test_native_chain_recovers_from_invalid_arguments_and_renders_both_results(isolated, monkeypatch):
    def invocation(name, arguments, token):
        return {"type": "function", "id": token, "function": {"name": name, "arguments": arguments}}

    async def model(messages, tools):
        assert tools and "patient_profile" not in {entry["function"]["name"] for entry in tools}
        replies = [row for row in messages if row["role"] == "tool"]
        if not replies:
            calls = [invocation("hospital_search", '{"place":"fictional-place"}', "invalid")]
        elif len(replies) == 1:
            assert json.loads(replies[-1]["content"]) == {"status": "invalid_arguments"}
            calls = [invocation("terminology_lookup", '{"query":"4548-4"}', "lab"),
                     invocation("medication_information", '{"query":"acetaminophen"}', "medicine")]
        else:
            assert [json.loads(row["content"])["status"] for row in replies[-2:]] == ["local_lookup", "local_lookup"]
            return {"role": "assistant", "content": "See both local records."}
        return {"role": "assistant", "content": "", "tool_calls": calls}

    monkeypatch.setattr(workflow.chat, "NATIVE_TOOLS", True)
    monkeypatch.setattr(workflow.chat, "generate", model)
    with local() as client:
        assert client.post("/api/guest").status_code == 204
        result = client.post("/api/conversations/message", json={"text": "Use the two lookup tools for 4548-4 and acetaminophen."})
        assert result.status_code == 200
        reply = result.json()["assistant"]
        assert reply["tool_calls"] == ["hospital_search", "terminology_lookup", "medication_information"]
        assert [item["kind"] for item in reply["terminology"]] == ["laboratory", "medication"]
