"""Profile the actual local provider stream, Gateway and application on a serial paired trial."""

import argparse
from collections import defaultdict
from functools import wraps
import json
from time import perf_counter

import httpx
from fastapi.testclient import TestClient

from common import BUNDLE, DEADLINE, HOME, MANIFEST, MODEL, ORIGIN, P21, read, setup, source_digest, write

ACTIVE = None


def timed(name, original):
    @wraps(original)
    def measure(*args, **kwargs):
        started = perf_counter()
        try:
            return original(*args, **kwargs)
        finally:
            if ACTIVE is not None:
                ACTIVE["stages_ms"][name] += round(1000 * (perf_counter() - started), 3)
    return measure


def async_timed(name, original):
    @wraps(original)
    async def measure(*args, **kwargs):
        started = perf_counter()
        try:
            return await original(*args, **kwargs)
        finally:
            if ACTIVE is not None:
                ACTIVE["stages_ms"][name] += round(1000 * (perf_counter() - started), 3)
    return measure


class MetadataTap(httpx.AsyncByteStream):
    def __init__(self, wrapped, row):
        self.wrapped, self.row = wrapped, row

    async def __aiter__(self):
        tail = b""
        async for chunk in self.wrapped:
            lines = (tail + chunk).split(b"\n")
            tail = lines.pop()
            for line in lines:
                if line and (event := json.loads(line)).get("done"):
                    for name in ("load_duration", "prompt_eval_duration", "eval_duration", "prompt_eval_count", "eval_count", "done_reason"):
                        if name in event:
                            self.row[name.replace("_duration", "_ms")] = round(event[name] / 1e6, 3) if name.endswith("_duration") else event[name]
            yield chunk

    async def aclose(self):
        await self.wrapped.aclose()


def instrument(clinical, application, policy):
    import ezcare_gateway.chat_gateway as gateway_module
    from ezcare_gateway import ChatGateway, OllamaProvider, ProviderFailure

    constructor, invoke = OllamaProvider.__init__, ChatGateway.invoke

    def init(self, *args, **kwargs):
        constructor(self, *args, **kwargs)

        async def response(resp):
            if ACTIVE is None or resp.request.url.path != "/api/chat":
                return
            payload = json.loads(resp.request.content)
            row = {"model": payload["model"], "message_roles": [m["role"] for m in payload["messages"]],
                   "context_tokens": payload["options"]["num_ctx"], "output_cap": payload["options"]["num_predict"],
                   "characters": sum(len(m["content"]) for m in payload["messages"]), "has_schema": "format" in payload,
                   "http_status": resp.status_code}
            ACTIVE["wire"].append(row)
            if resp.status_code == 200:
                resp.stream = MetadataTap(resp.stream, row)

        self._client.event_hooks["response"].append(response)

    async def observe(self, request, *args, **kwargs):
        item = {"task": request.task, "privacy": request.privacy}
        ACTIVE["gateway"].append(item)
        try:
            result = await invoke(self, request, *args, **kwargs)
            item.update(result="accepted", provider=result.provider)
            return result
        except ProviderFailure as error:
            item["result"] = str(error.code)
            raise

    OllamaProvider.__init__ = init
    OllamaProvider.complete_chat = async_timed("provider", OllamaProvider.complete_chat)
    ChatGateway.invoke = async_timed("gateway_total", observe)
    gateway_module._validated = timed("gateway_schema_and_output", gateway_module._validated)
    policy.accept_response = timed("gateway_application_guard", policy.accept_response)
    clinical.aeducation = async_timed("retrieval_calls", clinical.aeducation)
    clinical.evidence_for = async_timed("evidence_pipeline", clinical.evidence_for)
    application.clinical.clinical_reply = async_timed("response_pipeline", clinical.clinical_reply)


def run(label):
    global ACTIVE
    setup(f"profile-{label}")
    from backend.agents import clinical_conversation as clinical
    from backend.api import chat as application
    from backend.main import app
    from backend.providers import chat as policy

    source = source_digest()
    expected = read(P21 / "configuration.json")["source_sha256"]
    if (label == "baseline") != (source == expected):
        raise ValueError("Use the matching P2.1 baseline or changed P3 source.")
    dest = HOME / f"profile-{label}.json"
    if dest.exists():
        raise FileExistsError("Use a new run directory to repeat a completed profile.")
    with httpx.Client(base_url=ORIGIN, timeout=5, trust_env=False) as client:
        assert any(row["name"] == MODEL and row["digest"].removeprefix("sha256:") == MANIFEST
                   for row in client.get("/api/tags").raise_for_status().json()["models"])
        runtime = client.get("/api/version").raise_for_status().json()["version"]
        resident = any(row["name"] == MODEL for row in client.get("/api/ps").raise_for_status().json()["models"])
    instrument(clinical, application, policy)
    cases = []
    with TestClient(app, base_url="http://127.0.0.1:8799", client=("127.0.0.1", 51001)) as test:
        for fixture in read(BUNDLE / "fixtures.json")["profile_cases"]:
            test.cookies.clear()
            test.post("/api/guest").raise_for_status()
            conversation, turns = None, []
            for text in fixture["turns"]:
                capture = {"wire": [], "gateway": [], "stages_ms": defaultdict(float)}
                started = perf_counter()
                ACTIVE = capture
                try:
                    response = test.post("/api/conversations/message", json={"text": text, "conversation": conversation, "cloud": False})
                finally:
                    ACTIVE = None
                payload = response.json()
                conversation = payload.get("conversation", conversation)
                answer = payload.get("assistant", {})
                turns.append({"patient": text, "reply": answer.get("text"), "kind": answer.get("kind"), "status": response.status_code,
                              "elapsed_ms": round(1000 * (perf_counter() - started), 2), **capture})
            cases.append({"case_id": fixture["id"], "turns": turns})
            print(label, fixture["id"], len(turns), flush=True)
    with httpx.Client(base_url=ORIGIN, timeout=5, trust_env=False) as client:
        model_status = next((row for row in client.get("/api/ps").raise_for_status().json()["models"] if row["name"] == MODEL), {})
    footprint = {key: model_status[key] for key in ("size", "size_vram", "context_length") if key in model_status}
    write(dest, {"source_sha256": source, "model": MODEL, "model_manifest_sha256": MANIFEST, "ollama": runtime,
                 "initial_model_resident": resident, "resident_model_footprint": footprint,
                 "deadline_seconds": DEADLINE, "private_concurrency": 1, "cases": cases})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label", choices=("baseline", "candidate"))
    run(parser.parse_args().label)
