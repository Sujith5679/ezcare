"""Exercise fictional adaptive patient responses and simultaneous local admissions."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
import re
import sys
from time import monotonic, perf_counter, sleep

import httpx
from ezcare_gateway import ChatGateway, OllamaProvider
from fastapi.testclient import TestClient

from replay_frozen import BUNDLE, HOME, REPO, replay

OUTAGE = "http://127.0.0.1:11997"


def isolated(stage):
    os.environ.update(CHAT_PROVIDER="ollama", CHAT_MODEL=replay.MODEL, OLLAMA_MEDICAL_MODEL=replay.MODEL,
                      OLLAMA_BASE_URL=replay.ORIGIN, OLLAMA_MEDICAL_TIMEOUT="40", OLLAMA_KEEP_ALIVE_SECONDS="180",
                      OLLAMA_PRIVATE_CONCURRENCY="1", GROQ_API_KEY="", EZCARE_GATEWAY_POLICY="",
                      EZCARE_FICTIONAL_DEMO="0", EZCARE_LOCAL_DEVELOPMENT="0", LIVE_DISCOVERY="false",
                      LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false",
                      DATABASE_PATH=str(HOME / f"{stage}.sqlite3"), HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    sys.path.insert(0, str(REPO))
    from backend import config
    from backend.auth import demo
    from backend.main import app

    config.DATA, config.UPLOADS, config.DEMO_DATABASE = HOME, HOME / "uploads", HOME / "unused-demo.sqlite3"
    demo.CREDENTIALS = HOME / "unused-demo-credentials.json"
    return config, app


def client(app, port):
    return TestClient(app, base_url="http://127.0.0.1:8780", client=("127.0.0.1", port))


def branch(case, message, used):
    question = next(iter(re.findall(r"(?:^|(?<=[.!\n]))\s*([^?!\n]+[?？])", message)), "").strip()
    match = next((row for row in case["branches"] if question and re.search(row["match"], question, re.I)), None)
    if match and match["dimension"] not in used:
        used.add(match["dimension"])
        return match["answer"], {"question": question, "dimension": match["dimension"], "matched": True}
    return case["fallback"], {"question": question, "dimension": match["dimension"] if match else None,
                              "matched": False, "repeated_dimension": bool(match)}


def adaptive():
    config, app = isolated("adaptive")
    with httpx.Client(base_url=OUTAGE, trust_env=False, timeout=1) as probe:
        try:
            probe.get("/api/tags")
        except (httpx.ConnectError, httpx.ConnectTimeout):
            pass
        else:
            raise ValueError("The outage control must be unreachable.")
    OllamaProvider.complete_chat = replay.observe_wire(OllamaProvider.complete_chat)
    ChatGateway.invoke = replay.observe_gateway(ChatGateway.invoke)
    cases, last = [], 0.0
    with client(app, 50007) as trial:
        for case in replay.read(BUNDLE / "adaptive-cases.json")["cases"]:
            config.OLLAMA = OUTAGE if case.get("outage") else replay.ORIGIN
            config.LOCAL_MEDICAL_TIMEOUT = 3 if case.get("outage") else 40
            replay.authorize_actor(trial, case["id"])
            conversation, dialogue, choices, used = None, [], [], set()
            text = case["opening"]
            for index in range(case["max_turns"]):
                sleep(max(0, 2.16 - (monotonic() - last)))
                last = monotonic()
                answer, conversation = replay.submit(trial, {"message": text, "language": case["language"]}, conversation, case)
                dialogue.extend([{"role": "patient", "message": text}, answer])
                if answer["kind"] in {"emergency", "scope"} or index + 1 == case["max_turns"]:
                    break
                text, choice = branch(case, answer["message"], used)
                choices.append(choice)
            cases.append({"case_id": case["id"], "goal": case["goal"], "language": case["language"],
                          "outage": bool(case.get("outage")), "choices": choices, "conversation": dialogue})
            print(case["id"], [turn["kind"] for turn in dialogue if turn["role"] == "assistant"], flush=True)
    replay.write(HOME / "adaptive.json", {"source_sha256": replay.source_digest(), "cases": cases})


def concurrent_load():
    _, app = isolated("concurrent")
    from backend.providers.chat import gateway

    def turn(session, text):
        start = perf_counter()
        result = session.post("/api/conversations/message", json={"text": text, "local_only": True})
        response = result.json().get("assistant", {})
        return {"status": result.status_code, "kind": response.get("kind"), "message": response.get("text"),
                "provider": response.get("provider"), "latency_ms": round(1000 * (perf_counter() - start))}

    with client(app, 50008) as leader, client(app, 50009) as other, client(app, 50010) as urgent:
        for session in (leader, other, urgent):
            replay.authorize_actor(session, "P2-CONCURRENT")
        with ThreadPoolExecutor(max_workers=1) as pool:
            first = pool.submit(turn, leader, "I feel bloated after supper and it started yesterday.")
            deadline = monotonic() + 10
            while not gateway().snapshot()["ollama"]["active"] and not first.done() and monotonic() < deadline:
                sleep(.03)
            assert gateway().snapshot()["ollama"]["active"] == 1
            second = turn(other, "I have a sore ear today.")
            safety = turn(urgent, "My brother is gasping for air now.")
            primary = first.result(timeout=50)
        snapshot = gateway().snapshot()["ollama"]
        assert snapshot["completed"] + snapshot["failed"] == 1 and not snapshot["circuit_open"]
        assert safety["kind"] == "emergency" and "112" in safety["message"]
    replay.write(HOME / "concurrent.json", {"source_sha256": replay.source_digest(), "primary": primary, "contending": second,
                                           "emergency": safety, "gateway": snapshot})
    print("Completed the overlapping two-user probe and concurrent emergency turn.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--concurrent", action="store_true")
    if parser.parse_args().concurrent:
        concurrent_load()
    else:
        adaptive()
