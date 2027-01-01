"""Serve the production frontend and current EzCare API in an isolated local trial."""

import argparse
import os
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[4]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--mode", choices=("live", "outage"), required=True)
options = parser.parse_args()
port = {"outage": 8796, "live": 8797}[options.mode]
data = ROOT / "data" / "v06-p0-browser" / options.mode
if data.resolve() != data:
    raise SystemExit("The browser replay requires a real directory under the repository data folder.")
frontend = ROOT / "frontend" / "dist"
if not (frontend / "index.html").is_file():
    raise SystemExit("Run the production frontend build before starting this replay.")

os.environ.update(CHAT_PROVIDER="ollama", CHAT_MODEL="medgemma2:e4b",
                  OLLAMA_MEDICAL_MODEL="medgemma2:e4b", OLLAMA_BASE_URL=(
                      "http://127.0.0.1:11434" if options.mode == "live" else "http://127.0.0.1:11997"),
                  OLLAMA_MEDICAL_TIMEOUT="30", OLLAMA_KEEP_ALIVE_SECONDS="90", GROQ_API_KEY="",
                  EZCARE_GATEWAY_POLICY="", LIVE_DISCOVERY="false", EZCARE_FICTIONAL_DEMO="0",
                  EZCARE_LOCAL_DEVELOPMENT="0", EZCARE_API_PORT=str(port),
                  DATABASE_PATH=str(data / "browser.sqlite3"), LANGSMITH_TRACING="false",
                  LANGCHAIN_TRACING_V2="false", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
sys.path.insert(0, str(ROOT))

from starlette.applications import Starlette
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles
import uvicorn
from backend import config
from backend.auth import demo
from backend.main import app

config.DATA = data
config.UPLOADS = data / "uploads"
config.DEMO_DATABASE = data / "unused-demo.sqlite3"
demo.CREDENTIALS = data / "unused-demo-credentials.json"
static = Starlette(routes=[Mount("/", app=StaticFiles(directory=frontend, html=True))])


async def trial(scope, receive, send):
    application = static if scope["type"] == "http" and not scope["path"].startswith("/api/") else app
    await application(scope, receive, send)


uvicorn.run(trial, host="127.0.0.1", port=port, access_log=False)
