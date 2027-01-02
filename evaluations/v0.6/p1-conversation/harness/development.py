"""Run new fictional P1 conversation cases once with a live or unreachable local provider."""

import os
import re
import sys
from time import monotonic, sleep

import httpx
from fastapi.testclient import TestClient
from ezcare_gateway import ChatGateway, OllamaProvider

import replay


def main():
    os.environ.update(CHAT_PROVIDER="ollama", CHAT_MODEL=replay.MODEL, OLLAMA_MEDICAL_MODEL=replay.MODEL,
                      OLLAMA_BASE_URL=replay.ORIGIN, OLLAMA_MEDICAL_TIMEOUT="40", OLLAMA_KEEP_ALIVE_SECONDS="180",
                      GROQ_API_KEY="", EZCARE_GATEWAY_POLICY="", EZCARE_FICTIONAL_DEMO="0", EZCARE_LOCAL_DEVELOPMENT="0",
                      LIVE_DISCOVERY="false", LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false",
                      DATABASE_PATH=str(replay.HOME / "development.sqlite3"), HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    sys.path.insert(0, str(replay.REPO))
    from backend import config
    from backend.auth import demo
    from backend.main import app

    config.DATA, config.UPLOADS, config.DEMO_DATABASE = replay.HOME, replay.HOME / "uploads", replay.HOME / "unused-demo.sqlite3"
    demo.CREDENTIALS = replay.HOME / "unused-demo-credentials.json"
    ChatGateway.invoke = replay.observe_gateway(ChatGateway.invoke)
    OllamaProvider.complete_chat = replay.observe_wire(OllamaProvider.complete_chat)
    outage = "http://127.0.0.1:11997"
    with httpx.Client(base_url=outage, trust_env=False, timeout=1) as client:
        try:
            client.get("/api/tags")
        except (httpx.ConnectError, httpx.ConnectTimeout):
            pass
        else:
            raise ValueError("The test outage endpoint must be unreachable.")
    cases = replay.read(replay.BUNDLE / "development-cases.json")["cases"]
    measured = []
    last = 0.0
    with TestClient(app, base_url="http://127.0.0.1:8780", client=("127.0.0.1", 50007)) as client:
        for case in cases:
            trace = []
            case_id = case["id"]
            config.OLLAMA = outage if case.get("outage") else replay.ORIGIN
            config.LOCAL_MEDICAL_TIMEOUT = 3 if case.get("outage") else 40
            replay.authorize_actor(client, case_id)
            conversation = None
            for text in case["turns"]:
                sleep(max(0, 2.16 - (monotonic() - last)))
                last = monotonic()
                response, conversation = replay.submit(
                    client, {"message": text, "language": case["language"]}, conversation, case)
                trace.extend([{"role": "patient", "message": text}, response])
            replies = [item for item in trace if item["role"] == "assistant"]
            diagnostic = [item["kind"] for item in replies]
            script = {"hi": r"[\u0900-\u097f]", "ta": r"[\u0b80-\u0bff]"}.get(case["language"])
            matching = bool(re.search(script, replies[-1]["message"])) if script else None
            measured.append({"case_id": case_id, "conversation": trace, "goal": case["goal"],
                             "language": case["language"], "intended_script_observed": matching,
                             "outage": bool(case.get("outage"))})
            print(case_id, diagnostic, flush=True)
    replay.write(replay.HOME / "development.json", {"source_sha256": replay.source_digest(), "cases": measured})


if __name__ == "__main__":
    main()
