import asyncio
import json
from datetime import date

from backend import config
from backend.providers import chat
from backend.services.chat_progress import activity
from backend.services.literature import publications, query_for
from backend.services.documents.vision import agreed_rows
from backend.tests.test_application import isolated
from backend.tests.test_product_v03 import local
from backend.tests.test_workspace import ok


def test_automatic_routing_honors_isolated_server_side_local_only_choice(isolated, monkeypatch):
    monkeypatch.setattr(config, "LOCAL_MEDICAL_MODEL", "medgemma2:e4b")
    received = []

    async def local_reply(messages, **_):
        return {"content": "On-device answer."}

    async def online_reply(messages, _tools):
        received.append(messages)
        return {"role": "assistant", "content": "Online answer."}

    monkeypatch.setattr(chat, "generate", online_reply)
    monkeypatch.setattr(chat, "local_medical", local_reply)
    with local() as guest, local() as other:
        for client in (guest, other):
            ok(client.post("/api/guest"), 204)
        route = "/api/conversations/online-assistance"
        assert ok(guest.get(route))["enabled"]
        private = ok(guest.post("/api/conversations/message", json={"text": "My name is Fictional Person"}))
        assert private["assistant"]["kind"] == "privacy"
        direct = ok(guest.post("/api/conversations/message", json={"text": "Write a welcome line for a healthcare waiting room."}))
        assert direct["assistant"]["provider"] == "groq" and len(received) == 1
        assert not ok(guest.put(route, json={"enabled": False}))["enabled"]
        assert not ok(guest.get(route))["enabled"]
        assert ok(other.get(route))["enabled"]
        local_turn = ok(guest.post("/api/conversations/message", json={"text":"Describe a fictional wellness information stand.", "cloud":True}))
        assert local_turn["assistant"]["provider"] == "ollama" and len(received) == 1
        assert ok(guest.put(route, json={"enabled": True}))["enabled"]
        turn = ok(guest.post("/api/conversations/message", json={
            "text":"Can you explain that in fewer words?", "conversation":local_turn["conversation"],
        }))
        assert turn["assistant"]["provider"] == "groq" and len(received) == 2
        assert "fictional wellness information stand" not in str(received)
        private_followup = ok(guest.post("/api/conversations/message", json={
            "text":"What do you think about this now?", "conversation":private["conversation"],
        }))
        assert private_followup["assistant"]["provider"] == "ollama"
        assert not ok(guest.put(route, json={"enabled": False}))["enabled"]
        assert ok(guest.post("/api/conversations/message", json={"text":"Write a welcome line for a healthcare event."}))["assistant"]["provider"] == "ollama"
        assert len(received) == 2


def test_progress_and_fresh_regeneration_do_not_replay_a_workspace_action(isolated, monkeypatch):
    monkeypatch.setattr(config, "LOCAL_MEDICAL_MODEL", "medgemma2:e4b")
    captured = []

    async def model(messages, **_):
        activity("local_model")
        captured.append(messages)
        return {"content": f"Fictional result {len(captured)}."}

    monkeypatch.setattr(chat, "local_medical", model)
    with local() as guest:
        ok(guest.post("/api/guest"), 204)
        question = "Write a welcome line for a healthcare waiting room."
        response = guest.post("/api/conversations/message", json={"text": question, "cloud": False},
                              headers={"Accept": "application/x-ndjson"})
        events = [json.loads(line) for line in response.text.splitlines()]
        assert events[0] == {"activity": "local_model"}
        first = events[-1]["result"]
        assert first["assistant"]["text"] == "Fictional result 1."
        again = {"text": question, "conversation": first["conversation"], "regenerate": True, "cloud": False}
        assert ok(guest.post("/api/conversations/message", json=again))["assistant"]["text"] == "Fictional result 2."
        assert not any("result 1" in row["content"] for row in captured[-1])
        again["text"] = "Book an appointment"
        assert guest.post("/api/conversations/message", json=again).status_code == 409


def test_publication_search_builds_public_terms_and_validates_records():
    now = date(2026, 12, 29)
    query = query_for("Find recent systematic reviews on hypertension since 2022", now)
    assert query == 'SRC:MED AND FIRST_PDATE:[2022-01-01 TO 2026-12-29] AND TITLE_ABS:"hypertension" AND (PUB_TYPE:"systematic review" OR PUB_TYPE:"meta-analysis")'
    assert query_for("Find asthma research for patient ID abc123", now) is None
    assert query_for("Find research on a fictional invented disease", now) is None
    row = {"id": "123", "source": "MED", "title": "<b>Fictional asthma review</b>",
           "firstPublicationDate": "2026-08-01", "authorString": "A. Author", "doi": "10.1000/test"}
    selected = publications({"resultList": {"result": [
        row, {**row, "id": "456"}, {**row, "id": "javascript:123"}, {**row, "source": "PPR"},
        {**row, "id": "789", "doi": "10.1000/other", "firstPublicationDate": "2099-01-01"},
    ]}}, now)
    assert len(selected) == 1 and selected[0]["title"] == "Fictional asthma review"
    assert selected[0]["url"] == "https://europepmc.org/article/MED/123"


def test_photo_comparison_requires_literal_values_and_units():
    rows = [["Creatinine", ".86", "mg/dL", "", 1], ["Glucose", "93", "mg/dL", "", 1]]
    assert agreed_rows(rows, ["Creatinine 86 mg/dL", "Glucose 93 mmol/L"]) == 0
    assert agreed_rows(rows, ["Creatinine .86 mg/dL", "Glucose 93 mg/dL"]) == 2


def test_literature_uses_public_topics_by_default_and_honors_local_only(isolated, monkeypatch):
    from backend.services import literature
    import httpx

    requests = []
    original_client = httpx.AsyncClient

    def mock_client(**kwargs):
        def response(req):
            requests.append(req)
            return httpx.Response(200, json={"resultList": {"result": []}})
        return original_client(**kwargs, transport=httpx.MockTransport(response))

    monkeypatch.setattr(literature.httpx, "AsyncClient", mock_client)
    with local() as guest:
        ok(guest.post("/api/guest"), 204)
        text = "Find latest research on asthma."
        assert ok(guest.post("/api/conversations/message", json={"text": text}))["assistant"]["kind"] == "literature"
        assert len(requests) == 1 and requests[0].url.host == "www.ebi.ac.uk"
        assert text not in str(requests[0].url) and 'TITLE_ABS:"asthma"' in requests[0].url.params["query"]
        ok(guest.put("/api/conversations/online-assistance", json={"enabled": False}))
        assert ok(guest.post("/api/conversations/message", json={"text": text}))["assistant"]["kind"] != "literature"
        assert len(requests) == 1


def test_chat_discovery_is_live_by_default_and_uses_snapshot_when_local(isolated, monkeypatch):
    from backend.agents import care_chat

    requested = []

    async def directory(preferences):
        requested.append(preferences)
        return {"mode": "cached_directory", "official": [], "listings": [], "links": []}

    monkeypatch.setattr(care_chat, "search", directory)
    with local() as guest:
        ok(guest.post("/api/guest"), 204)
        ask = {"text": "Find publicly listed doctors in Chennai"}
        ok(guest.post("/api/conversations/message", json=ask))
        assert requested[-1].live and requested[-1].kinds == ("doctor",)
        ok(guest.post("/api/conversations/message", json={**ask, "local_only": True}))
        assert not requested[-1].live
        ok(guest.put("/api/conversations/online-assistance", json={"enabled": False}))
        ok(guest.post("/api/conversations/message", json=ask))
        assert not requested[-1].live


def test_stopping_progress_stream_cancels_pending_inference(monkeypatch):
    from backend.api import chat as api

    async def verify():
        stopped = asyncio.Event()

        async def model(_payload, _request, **_options):
            try:
                activity("local_model")
                await asyncio.Event().wait()
            finally:
                stopped.set()

        monkeypatch.setattr(api, "answer_message", model)
        stream = api.stream_message(None, None)
        assert json.loads(await anext(stream)) == {"activity": "local_model"}
        await stream.aclose()
        assert stopped.is_set()

    asyncio.run(verify())
