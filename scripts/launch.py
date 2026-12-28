import argparse
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from urllib.parse import urlsplit

from backend import config
from backend.auth.demo import CREDENTIALS, seed

URL = config.UI_ORIGIN
FRONTEND = config.ROOT / "frontend"


def ready(url):
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=1) as response:
            return response.status == 200
    except OSError:
        return False


def ports_available():
    for port in (config.UI_PORT, config.API_PORT):
        with socket.socket() as connection:
            try:
                connection.bind(("127.0.0.1", port))
            except OSError:
                raise ValueError(f"Port {port} is busy. Stop the existing local service before launching.") from None


def stop(processes):
    for process in reversed(processes):
        if process.poll() is None:
            try:
                process.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGINT)
            except OSError:
                process.terminate()
    for process in reversed(processes):
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--node", required=True)
    parser.add_argument("--no-browser", action="store_true")
    arguments = parser.parse_args()
    processes = []
    try:
        ports_available()
        seed()
        env = {**os.environ, "PYTHONUNBUFFERED": "1", "HF_HUB_OFFLINE": "1",
               "TRANSFORMERS_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1",
               "HF_HOME": str(config.DATA / "hf-cache"), "LANGSMITH_TRACING": "false"}
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
        bundled = config.KNOWLEDGE / "local-data/pretraining-runtime/ollama"
        managed_ollama = (config.PROVIDER == "ollama" and (bundled / "ollama.exe").is_file()
                          and not ready(config.OLLAMA + "/api/tags"))
        if managed_ollama:
            origin = urlsplit(config.OLLAMA)
            runner_env = {**env, "OLLAMA_HOST": origin.netloc, "OLLAMA_MODELS": str(bundled / "models"),
                          "OLLAMA_NO_CLOUD": "1", "OLLAMA_NOPRUNE": "1", "OLLAMA_NUM_PARALLEL": "1",
                          "OLLAMA_MAX_LOADED_MODELS": "1"}
            runner_env.pop("GROQ_API_KEY", None)
            processes.append(subprocess.Popen([str(bundled / "ollama.exe"), "serve"],
                                              cwd=config.ROOT, env=runner_env, creationflags=flags))
        processes.append(subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", str(config.API_PORT),
             "--no-proxy-headers", "--no-access-log", "--timeout-graceful-shutdown", "4"],
            cwd=config.ROOT, env=env, creationflags=flags,
        ))
        # Vite has no need to inherit the provider's environment.
        public_env = {key: value for key, value in os.environ.items()
                      if not any(fragment in key.upper() for fragment in ("KEY", "TOKEN", "SECRET", "PASSWORD", "GROQ"))}
        processes.append(subprocess.Popen(
            [arguments.node, str(FRONTEND / "node_modules/vite/bin/vite.js")],
            cwd=FRONTEND, env=public_env, creationflags=flags,
        ))
        deadline = time.monotonic() + 35
        while not (ready(config.API_ORIGIN + "/api/status") and ready(URL + "/api/status") and ready(URL)
                   and (not managed_ollama or ready(config.OLLAMA + "/api/tags"))):
            if time.monotonic() >= deadline or any(process.poll() is not None for process in processes):
                raise ValueError("EzCare did not become ready. Check the service output.")
            time.sleep(0.35)
        print(f"EzCare Simple is ready at {URL}. Press Ctrl+C to stop the local services.", flush=True)
        print(f"Demo credentials file: {CREDENTIALS}", flush=True)
        if not (config.KNOWLEDGE / config.ASSET_MANIFEST).is_file():
            print("Optional local assets are missing. See README.md for installing the approved bundle.", flush=True)
        if config.PROVIDER == "groq" and not config.GROQ_KEY:
            print("Groq is unconfigured. Set GROQ_API_KEY in .env and restart when ready.", flush=True)
        if not arguments.no_browser:
            webbrowser.open(URL)
        while all(process.poll() is None for process in processes):
            time.sleep(0.35)
        for process in processes:
            if process.returncode:
                raise ValueError(f"An EzCare service exited with code {process.returncode}.")
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError) as error:
        print(f"Startup error: {error}", file=sys.stderr)
        return 1
    finally:
        stop(processes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
