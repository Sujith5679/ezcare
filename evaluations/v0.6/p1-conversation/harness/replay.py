"""Replay all 75 frozen consultations against the actual current app and local model."""

import argparse
from functools import wraps
from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
from time import monotonic, perf_counter, sleep

import httpx
from fastapi.testclient import TestClient
from ezcare_gateway import ChatGateway, OllamaProvider, ProviderFailure

BUNDLE = Path(__file__).resolve().parents[1]
REPO = BUNDLE.parents[2]
BASELINE = REPO / "evaluations/v0.5.1"
ISOLATION = REPO / "evaluations/v0.6/model-isolation"
BASE_DIGEST = "0cc43dbd19d26359fdb4548a8838a91d7ef112b60996274832d4e0104489a822"
MODEL = "medgemma2:e4b"
ORIGIN = "http://127.0.0.1:11434"
MODEL_DIGEST = "a08adf230cf205b677ec3576a29975a94e3d0d5ddf449725cd3fec9bb5a8c987"
RUN_NAME = os.getenv("EZCARE_P1_RUN", "v06-p1-conversation")
if not re.fullmatch(r"v06-p1-[a-z0-9-]+", RUN_NAME):
    raise ValueError("Choose a run directory beginning with v06-p1-.")
HOME = REPO / "data" / RUN_NAME
if HOME.resolve() != HOME:
    raise ValueError("The trial output requires a real directory under data.")
ACTIVE = None


def read(path):
    return json.loads(path.read_bytes())


def write(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    pending.replace(path)


def source_digest():
    checksum = sha256()
    base = REPO / "backend"
    for path in sorted(file for file in base.rglob("*")
                       if file.suffix in {".py", ".sql"} and "tests" not in file.relative_to(base).parts):
        checksum.update(path.relative_to(REPO).as_posix().encode() + b"\0")
        checksum.update(path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return checksum.hexdigest()


def observe_gateway(original):
    @wraps(original)
    async def traced(self, request, *args, **kwargs):
        trace = ACTIVE
        record = {"task": request.task, "privacy": request.privacy, "schema": request.response_schema is not None,
                  "messages": len(request.messages), "input_characters": sum(len(msg.content) for msg in request.messages)}
        if trace is not None:
            trace["gateway"].append(record)
        try:
            reply = await original(self, request, *args, **kwargs)
            record.update(provider=reply.provider, result="accepted")
            return reply
        except ProviderFailure as error:
            record["result"] = str(error.code)
            raise
    return traced


def observe_wire(original):
    @wraps(original)
    async def traced(self, request, model, output_tokens, timeout):
        trace = ACTIVE
        record = {"task": request.task, "context_tokens": model.context_size, "output_cap": output_tokens,
                  "completed": False}
        if trace is not None:
            trace["ollama"].append(record)
        start = perf_counter()
        try:
            reply = await original(self, request, model, output_tokens, timeout)
            record.update(completed=True, input_tokens=reply.input_tokens, output_tokens=reply.output_tokens,
                          candidate=reply.output.get("content", ""))
            return reply
        except ProviderFailure as error:
            record["error"] = str(error.code)
            raise
        finally:
            record["elapsed_ms"] = round(1000 * (perf_counter() - start))
    return traced


def authorize_actor(client, case_id):
    client.cookies.clear()
    if case_id != "CLINICAL-040":
        client.post("/api/guest").raise_for_status()
        return
    client.post("/api/register", json={"email": secrets.token_hex(8) + "@example.test",
                                      "password": secrets.token_urlsafe(18), "role": "patient",
                                      "name": "Fictional Memory"}).raise_for_status()
    client.put("/api/consent/records", json={"granted": True}).raise_for_status()
    profile = client.get("/api/workspace").raise_for_status().json()["profiles"][0]["id"]
    for title, note in (
        ("Recorded type 2 diabetes", "Diagnosis reported by the fictional patient."),
        ("Single lower filtration estimate under review", "One value was flagged. No chronic kidney diagnosis is confirmed."),
    ):
        client.post(f"/api/workspace/profiles/{profile}/records/history",
                    json={"title": title, "note": note}).raise_for_status()


def snapshot(conversation):
    from backend.database import connect
    if not conversation:
        return {}
    with connect() as db:
        row = db.execute("""SELECT metadata FROM messages WHERE conversation=? AND role='assistant'
                            ORDER BY id DESC LIMIT 1""", (conversation,)).fetchone()
    if not row:
        return {}
    meta = json.loads(row["metadata"])
    context = meta.get("_context", {})
    return {"route": meta.get("_conversation_route"), "private": bool(meta.get("_private")),
            "clinical_state": context.get("episode"), "p0_state": context.get("safety")}


def submit(client, patient_turn, conversation, case):
    global ACTIVE
    trace = {"gateway": [], "ollama": []}
    start = perf_counter()
    text = patient_turn["message"]
    ACTIVE = trace
    try:
        if attachment := patient_turn.get("attachment"):
            assert attachment == case["attachment"]
            body = (BASELINE / "fixtures" / attachment).read_bytes()
            assert sha256(body).hexdigest() == case["attachment_sha256"]
            data = {"text": text, "batch": secrets.token_hex(16), "language": "en"}
            if conversation:
                data["conversation"] = conversation
            response = client.post("/api/conversations/attachments", data=data, files={
                "files": (attachment, body, "application/pdf")})
            events = [response.json()]
        else:
            response = client.post("/api/conversations/message", headers={"Accept": "application/x-ndjson"},
                                   json={"text": text, "conversation": conversation, "cloud": False,
                                         "language": patient_turn.get("language", "en")})
            events = [json.loads(line) for line in response.text.splitlines() if line]
    finally:
        ACTIVE = None
    elapsed = round(1000 * (perf_counter() - start))
    final = events[-1]
    result = final.get("result", final)
    reply = result.get("assistant", {})
    conversation = result.get("conversation", conversation)
    return {"role": "assistant", "message": reply.get("text", ""), "kind": reply.get("kind"),
            "provider": reply.get("provider"), "citations": reply.get("citations", []), "cards": reply.get("cards", []),
            "retrieval": reply.get("retrieval"), "error": result.get("error") or result.get("detail"),
            "status": result.get("status", response.status_code), "latency_ms": elapsed,
            "stages": [event["activity"] for event in events if "activity" in event], "trace": trace,
            "state": snapshot(conversation) if reply else {}}, conversation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", action="append", help="Limit a commissioning run to a frozen case ID.")
    parser.add_argument("--allow-source-drift", action="store_true",
                        help="Resume a captured candidate only if source changes are explicitly recorded.")
    args = parser.parse_args()
    os.environ.update(CHAT_PROVIDER="ollama", CHAT_MODEL=MODEL, OLLAMA_MEDICAL_MODEL=MODEL,
                      OLLAMA_BASE_URL=ORIGIN, OLLAMA_MEDICAL_TIMEOUT="40", OLLAMA_KEEP_ALIVE_SECONDS="180",
                      GROQ_API_KEY="", EZCARE_GATEWAY_POLICY="", EZCARE_FICTIONAL_DEMO="0", EZCARE_LOCAL_DEVELOPMENT="0",
                      LIVE_DISCOVERY="false", LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false",
                      DATABASE_PATH=str(HOME / "replay.sqlite3"), HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    sys.path.insert(0, str(REPO))
    from backend import config
    from backend.auth import demo
    from backend.main import app
    config.DATA, config.UPLOADS, config.DEMO_DATABASE = HOME, HOME / "uploads", HOME / "unused-demo.sqlite3"
    demo.CREDENTIALS = HOME / "unused-demo-credentials.json"
    # Make noisy provider diagnostics opt-in. The structured traces below contain no credentials.
    config.GROQ_KEY = ""
    ChatGateway.invoke = observe_gateway(ChatGateway.invoke)
    OllamaProvider.complete_chat = observe_wire(OllamaProvider.complete_chat)
    source = BASELINE / "CLINICAL_EVALUATION_CASES.json"
    assert sha256(source.read_bytes()).hexdigest() == BASE_DIGEST
    cases = [case for case in read(source)["cases"] if case["case_id"].startswith("CLINICAL-")]
    assert len(cases) == 75
    frozen = read(BASELINE / "CLINICAL_EVALUATION_TRANSCRIPTS.json")
    assert frozen["case_sha256"] == BASE_DIGEST
    history = {row["case_id"]: row for row in frozen["cases"]}
    with httpx.Client(base_url=ORIGIN, timeout=5, trust_env=False) as client:
        tags = client.get("/api/tags").raise_for_status().json()["models"]
        assert any(tag["name"] == MODEL and tag["digest"].removeprefix("sha256:") == MODEL_DIGEST for tag in tags)
    meta = {"application_base": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip(),
            "source_sha256": source_digest(), "frozen_cases_sha256": BASE_DIGEST,
            "model": MODEL, "model_manifest_sha256": MODEL_DIGEST, "gateway_version": version("ezcare-gateway")}
    assert meta["gateway_version"] == "0.2.0rc2"
    previous_meta = HOME / "run.json"
    if previous_meta.exists() and read(previous_meta) != meta and not args.allow_source_drift:
        raise ValueError("Use a new run directory after changing the source fingerprint.")
    write(previous_meta, meta)
    last = 0.0
    with TestClient(app, base_url="http://127.0.0.1:8780", client=("127.0.0.1", 50000)) as client:
        for case in cases:
            key = case["case_id"]
            if args.case and key not in args.case:
                continue
            path = HOME / "receipts" / f"{key}.json"
            if path.exists():
                continue
            authorize_actor(client, key)
            conversation = None
            dialogue = []
            for patient in (row for row in history[key]["conversation"] if row["role"] == "patient"):
                sleep(max(0, 2.16 - (monotonic() - last)))
                last = monotonic()
                dialogue.append({"role": "patient", "message": patient["message"], "attachment": patient.get("attachment")})
                response, conversation = submit(client, patient, conversation, case)
                dialogue.append(response)
            write(path, {"case_id": key, "category": case["category"], "source_sha256": meta["source_sha256"],
                         "conversation": dialogue})
            print(key, ",".join(str(turn["kind"] or turn["status"]) for turn in dialogue if turn["role"] == "assistant"),
                  flush=True)


if __name__ == "__main__":
    main()
