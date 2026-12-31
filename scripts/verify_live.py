"""Integration smoke checks against configured network providers using only public or fictional inputs."""

from fastapi.testclient import TestClient

from backend import config
from backend.main import app


def verify():
    print(f"Inference provider: {config.PROVIDER} / {config.MODEL}", flush=True)
    with TestClient(app, base_url="http://127.0.0.1:8780") as client:
        assert client.post("/api/guest").status_code == 204
        assert client.get("/api/conversations/online-assistance").json()["enabled"]
        for label, text, mode, follow in [
            ("direct", "Write a welcome line for a fictional healthcare waiting room named Nimble Finch.", "ask", False),
            ("follow_up", "What is the name of that healthcare waiting room? Give only the name.", "ask", True),
            ("native_chain", "For a software check, use terminology_lookup for 4548-4, then use "
                             "medication_information for acetaminophen. Show the two result cards.", "ask", False),
            ("tool", "Use your hospital_search tool now to find hospitals in Connaught Place, Delhi, within 3 km.", "ask", False),
            ("rag_tool", "Use your medical_knowledge tool to find local source excerpts about hypertension, and show me the sources.", "ask", False),
            ("local_evidence", "hypertension", "evidence", False),
            ("live_literature", "Find recent systematic reviews on hypertension.", "ask", False),
        ]:
            data = {"text": text, "mode": mode, "cloud": True}
            if follow:
                data["conversation"] = conversation
            response = client.post("/api/conversations/message", json=data)
            if response.status_code != 200:
                print(label, response.status_code, response.json().get("detail"), flush=True)
                continue
            turn = response.json()
            conversation = turn["conversation"]
            reply = turn["assistant"]
            print(label, response.status_code,
                  {key: reply[key] for key in ("kind", "provider", "tool_calls", "retrieval") if key in reply},
                  "citations", len(reply.get("citations", [])),
                  "directory", [item["mode"] for item in reply.get("directories", [])],
                  "contextual_name_correct", "nimble finch" in reply["text"].casefold() if follow else None,
                  flush=True)
        for city in ("delhi", "bengaluru"):
            response = client.post("/api/discovery", json={"place": city, "kinds": ["hospital", "clinic"],
                                                            "radius_km": 5, "live": True})
            result = response.json()
            print("public_directory", city, response.status_code, result.get("mode"), len(result.get("listings", [])),
                  result.get("official_mode"), len(result.get("official", [])), flush=True)


if __name__ == "__main__":
    verify()
