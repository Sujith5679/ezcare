"""Isolated local evaluation paths and pinned provider settings."""

import json
import os
from pathlib import Path
import re
import sys

BUNDLE = Path(__file__).resolve().parents[1]
REPO = BUNDLE.parents[2]
RUN = os.getenv("EZCARE_P3_RUN", "v06-p3-integration")
if not re.fullmatch(r"v06-p3-[a-z0-9-]+", RUN):
    raise ValueError("Choose a run directory beginning with v06-p3-.")
HOME = REPO / "data" / RUN
if HOME.resolve() != HOME:
    raise ValueError("Use a real directory under ignored data storage.")
BASE_REVISION = "a361621"
DEADLINE = 40
ORIGIN = "http://127.0.0.1:11434"
MODEL = "medgemma2:e4b"
MANIFEST = "a08adf230cf205b677ec3576a29975a94e3d0d5ddf449725cd3fec9bb5a8c987"
P21 = BUNDLE.parent / "p2.1-diagnostics"
P0 = BUNDLE.parent / "p0-safety"
P1 = BUNDLE.parent / "p1-conversation"
ISOLATION = BUNDLE.parent / "model-isolation"
sys.path[1:1] = [str(REPO), str(P1 / "harness"), str(P0 / "harness"), str(ISOLATION / "harness")]
from replay import source_digest


def read(path):
    return json.loads(path.read_bytes())


def write(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def setup(stage, *, outage=False, demo=False, port=8799):
    data = HOME / stage
    data.mkdir(parents=True, exist_ok=True)
    os.environ.update(CHAT_PROVIDER="ollama", CHAT_MODEL=MODEL, OLLAMA_MEDICAL_MODEL=MODEL,
                      OLLAMA_BASE_URL="http://127.0.0.1:11997" if outage else ORIGIN,
                      OLLAMA_MEDICAL_TIMEOUT=str(DEADLINE if not outage else 3), OLLAMA_KEEP_ALIVE_SECONDS="180",
                      OLLAMA_PRIVATE_CONCURRENCY="1", GROQ_API_KEY="", EZCARE_GATEWAY_POLICY="", LIVE_DISCOVERY="false",
                      EZCARE_FICTIONAL_DEMO="1" if demo else "0", EZCARE_LOCAL_DEVELOPMENT="0", EZCARE_API_PORT=str(port),
                      DATABASE_PATH=str(data / "fictional.sqlite3"), HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                      LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false")
    from backend import config

    config.DATA, config.UPLOADS = data, data / "uploads"
    config.DEMO_DATABASE = data / ("fictional.sqlite3" if demo else "unused-demo.sqlite3")
    from backend.auth import demo as demo_accounts

    demo_accounts.CREDENTIALS = data / "temporary-credentials.json"
    return config
