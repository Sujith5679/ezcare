"""Compare the bundled Gateway to a separate frozen checkout using fictional inputs."""

import argparse
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from dotenv import dotenv_values

PROBE = '''
import json
import os
import time

from fastapi.testclient import TestClient

from backend.main import app

tests = [
    ("emergency", "I cannot breathe", False),
    ("medical", "My blood pressure is 145/95 mmHg. What does this reading mean?", False),
]
if os.environ["EZCARE_GATEWAY_PROBE_ONLINE"] == "1":
    tests.extend([
        ("general", "Write a welcome line for a healthcare waiting room.", True),
        ("native_tools", "Use terminology_lookup for LOINC 4548-4, then use medication_information for acetaminophen. Show both healthcare reference cards.", True),
    ])
rows = []
with TestClient(app, base_url="http://127.0.0.1:8780") as client:
    assert client.post("/api/guest").status_code == 204
    for case, prompt, cloud in tests:
        count = 1 if case == "native_tools" else int(os.environ["EZCARE_GATEWAY_PROBE_SAMPLES"])
        for _ in range(count):
            start = time.perf_counter()
            response = client.post("/api/conversations/message", json={"text": prompt, "cloud": cloud})
            took = round((time.perf_counter() - start) * 1000, 1)
            assistant = response.json().get("assistant", {})
            rows.append({"case": case, "status": response.status_code, "latency_ms": took,
                         "kind": assistant.get("kind"), "provider": assistant.get("provider"),
                         "tool_calls": assistant.get("tool_calls", []),
                         "citations": len(assistant.get("citations", []))})
print(json.dumps(rows))
'''


def evaluate(root, settings, samples, live, wheel=None):
    # Each checkout owns its own throwaway database. Reuse the installed local runtime.
    audit = root / "data" / "audit" / "gateway"
    audit.mkdir(parents=True, exist_ok=True)
    environment = {**os.environ, **{key: value for key, value in settings.items() if value is not None},
                   "DATABASE_PATH": str(audit / (uuid4().hex + ".sqlite3")),
                   "EZCARE_FICTIONAL_DEMO": "0", "EZCARE_LOCAL_DEVELOPMENT": "false", "LIVE_DISCOVERY": "false",
                   "EZCARE_API_PORT": "8780", "EZCARE_UI_PORT": "5180", "CHAT_PROVIDER": "groq",
                   "EZCARE_GATEWAY_PROBE_ONLINE": str(int(live)), "EZCARE_GATEWAY_PROBE_SAMPLES": str(samples)}
    environment.pop("PYTHONPATH", None)
    if wheel is not None:
        environment["PYTHONPATH"] = str(wheel.resolve())
    result = subprocess.run([sys.executable, "-c", PROBE], cwd=root, env=environment,
                            capture_output=True, text=True, timeout=360, check=True)
    return json.loads(result.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--baseline-gateway-wheel", type=Path, help="Use this exact Gateway wheel for the baseline subprocess.")
    parser.add_argument("--baseline-label", default="v0.5.0")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--samples", type=int, choices=range(1, 6), default=3)
    parser.add_argument("--live-groq", action="store_true", help="Use the owner-authorized free Groq key for public probes.")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    config = dotenv_values(root / ".env")
    shared = {key: config.get(key, os.getenv(key)) for key in (
        "OLLAMA_BASE_URL", "OLLAMA_MEDICAL_MODEL", "OLLAMA_MEDICAL_TIMEOUT", "OLLAMA_KEEP_ALIVE_SECONDS",
    )}
    shared.update({"GROQ_API_KEY": (config.get("GROQ_API_KEY") or os.getenv("GROQ_API_KEY")) if args.live_groq else "",
                   "CHAT_MODEL": "openai/gpt-oss-20b", "EZCARE_GATEWAY_POLICY": "",
                   "KNOWLEDGE_DATA_PATH": str((root / (config.get("KNOWLEDGE_DATA_PATH") or "data/assets")).resolve())})
    if args.live_groq and not shared["GROQ_API_KEY"]:
        parser.error("Set an authorized free Groq key before running live probes.")
    rows = {
        args.baseline_label: evaluate(args.baseline.resolve(), shared, args.samples, args.live_groq, args.baseline_gateway_wheel),
        "gateway": evaluate(root, shared, args.samples, args.live_groq),
    }
    summary = {label: {case: round(statistics.median(row["latency_ms"] for row in entries if row["case"] == case), 1)
                       for case in dict.fromkeys(row["case"] for row in entries)} for label, entries in rows.items()}
    args.output.write_text(json.dumps({"samples_per_case": args.samples, "rows": rows, "median_ms": summary}, indent=2) + "\n",
                           encoding="utf-8")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
