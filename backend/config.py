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
LOCAL_MEDICAL_MODEL = os.environ.get("OLLAMA_MEDICAL_MODEL", "").strip()
LOCAL_MEDICAL_TIMEOUT = int(os.environ.get("OLLAMA_MEDICAL_TIMEOUT", "14"))
OLLAMA_KEEP_ALIVE = int(os.environ.get("OLLAMA_KEEP_ALIVE_SECONDS", "0"))
OLLAMA_PRIVATE_CONCURRENCY = int(os.environ.get("OLLAMA_PRIVATE_CONCURRENCY", "1"))
GATEWAY_POLICY = path("EZCARE_GATEWAY_POLICY", "") if os.environ.get("EZCARE_GATEWAY_POLICY") else None
KNOWLEDGE = path("KNOWLEDGE_DATA_PATH", "data/assets")
ASSET_MANIFEST = "bundle.json"
DATA = ROOT / "data"
DB = path("DATABASE_PATH", "data/ezcare.sqlite3")
UPLOADS = DATA / "uploads"
OSM = path("OSM_DIRECTORY_PATH", str(KNOWLEDGE / "local-data/pretraining-runtime/geofabrik-india/directory.json"))
OCR = path("TESSERACT_PATH", str(KNOWLEDGE / "local-data/ocr/tesseract/tesseract.exe"))
LIVE = flag("LIVE_DISCOVERY", True)
OVERPASS = os.getenv("LIVE_OVERPASS_URL", "https://overpass.openstreetmap.fr/api/interpreter")
UI_PORT = int(os.getenv("EZCARE_UI_PORT", "5180"))
API_PORT = int(os.getenv("EZCARE_API_PORT", "8780"))
UI_ORIGIN = f"http://127.0.0.1:{UI_PORT}"
API_ORIGIN = f"http://127.0.0.1:{API_PORT}"
LOCAL_DEVELOPMENT = flag("EZCARE_LOCAL_DEVELOPMENT", False)
LOCAL_ACCOUNTS = ("patient@ezcare.test", "doctor@ezcare.test")
TRACK_B_ACCOUNTS = ("patient1@ezcare.test", "doctor1@ezcare.test")
ALL_LOCAL_ACCOUNTS = LOCAL_ACCOUNTS + TRACK_B_ACCOUNTS
FICTIONAL_DEMO = flag("EZCARE_FICTIONAL_DEMO", False)
DEMO_DATABASE = DATA / "demo-v051.sqlite3"
DEMO_ACCOUNTS = tuple(f"demo.{label}@ezcare.test" for label in (
    "patient", "doctor", "admin", "family", "dermatologist", "cardiologist",
))
if FICTIONAL_DEMO:
    GROQ_KEY = ""
    LIVE = False


def uses_local_account(request, email):
    if email in DEMO_ACCOUNTS:
        return bool(FICTIONAL_DEMO and DB.resolve() == DEMO_DATABASE.resolve()
                    and request.client and request.client.host in {"127.0.0.1", "::1"})
    return email not in ALL_LOCAL_ACCOUNTS or (
        LOCAL_DEVELOPMENT and request.client is not None
        and request.client.host in {"127.0.0.1", "::1"}
    )


def validate():
    if FICTIONAL_DEMO != (DB.resolve() == DEMO_DATABASE.resolve()):
        raise ValueError("The fictional clinic requires EZCARE_FICTIONAL_DEMO=1 and DATABASE_PATH=data/demo-v051.sqlite3.")
    if not all(1024 <= port <= 65535 for port in (UI_PORT, API_PORT)) or UI_PORT == API_PORT:
        raise ValueError("Use distinct local frontend and API ports between 1024 and 65535.")
    if PROVIDER not in {"groq", "ollama"}:
        raise ValueError("CHAT_PROVIDER must be groq or ollama.")
    if not 2 <= LOCAL_MEDICAL_TIMEOUT <= 40:
        raise ValueError("OLLAMA_MEDICAL_TIMEOUT must be between 2 and 40 seconds.")
    if not 0 <= OLLAMA_KEEP_ALIVE <= 180:
        raise ValueError("OLLAMA_KEEP_ALIVE_SECONDS must be between 0 and 180.")
    if not 1 <= OLLAMA_PRIVATE_CONCURRENCY <= 4:
        raise ValueError("OLLAMA_PRIVATE_CONCURRENCY must be between 1 and 4.")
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
        if (endpoint.scheme != "https" or endpoint.hostname not in {
                "overpass.openstreetmap.fr", "overpass-api.de", "overpass.kumi.systems",
            } or endpoint.port not in {None, 443} or endpoint.username or endpoint.password
                or endpoint.path != "/api/interpreter" or endpoint.query or endpoint.fragment):
            raise ValueError("LIVE_OVERPASS_URL must use an approved public HTTPS Overpass endpoint.")
