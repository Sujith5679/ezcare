import os
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def path(name, default):
    return (ROOT / os.environ.get(name, default)).resolve()


def flag(name, default):
    value = os.environ.get(name, str(default)).lower()
    if value not in {"true", "false", "1", "0"}:
        raise ValueError(f"{name} must be true or false.")
    return value in {"true", "1"}


PROVIDER = os.environ.get("CHAT_PROVIDER", "groq").lower()
MODEL = os.environ.get("CHAT_MODEL", "").strip() or (
    "openai/gpt-oss-20b" if PROVIDER == "groq" else "medgemma2:e4b"
)
GROQ_KEY = os.environ.get("GROQ_API_KEY", "").strip()
if GROQ_KEY == "your_groq_api_key_here":
    GROQ_KEY = ""
OLLAMA = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
KNOWLEDGE = path("KNOWLEDGE_DATA_PATH", "data/assets")
DATA = ROOT / "data"
DB = path("DATABASE_PATH", "data/ezcare.sqlite3")
UPLOADS = DATA / "uploads"
OSM = path("OSM_DIRECTORY_PATH", str(KNOWLEDGE / "local-data/pretraining-runtime/geofabrik-india/directory.json"))
OCR = path("TESSERACT_PATH", str(KNOWLEDGE / "local-data/ocr/tesseract/tesseract.exe"))
LIVE = flag("LIVE_DISCOVERY", True)
OVERPASS = os.getenv("LIVE_OVERPASS_URL", "https://overpass.openstreetmap.fr/api/interpreter")
UI_ORIGIN = "http://127.0.0.1:5180"


def validate():
    if PROVIDER not in {"groq", "ollama"}:
        raise ValueError("CHAT_PROVIDER must be groq or ollama.")
    origin = urlsplit(OLLAMA)
    if (
        origin.scheme != "http" or origin.hostname not in {"127.0.0.1", "localhost", "::1"}
        or origin.username or origin.password or origin.path or origin.query or origin.fragment
    ):
        raise ValueError("OLLAMA_BASE_URL must be a loopback HTTP origin.")
    # Application writes are confined to Simple even when a source path points into Core.
    if not DB.is_relative_to(DATA.resolve()):
        raise ValueError("DATABASE_PATH must be under EzCare Simple's data directory.")
    if DB == (DATA / "knowledge").resolve() or DB.is_relative_to((DATA / "knowledge").resolve()):
        raise ValueError("DATABASE_PATH must be outside the knowledge directory.")
    if LIVE:
        endpoint = urlsplit(OVERPASS)
        if endpoint.scheme != "https" or not endpoint.netloc or endpoint.username or endpoint.fragment:
            raise ValueError("LIVE_OVERPASS_URL must be an HTTPS Overpass endpoint.")
