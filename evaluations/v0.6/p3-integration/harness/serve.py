"""Serve the production build and API on loopback with an isolated fictional database."""

import argparse

import uvicorn
from starlette.applications import Starlette
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles

from common import REPO, setup

PORTS = {"roles": 8799, "clinical": 8800, "outage": 8801}


def main(mode):
    config = setup(f"browser-{mode}", outage=mode == "outage", demo=mode == "roles", port=PORTS[mode])
    if mode == "roles":
        config.PROVIDER, config.MODEL, config.LOCAL_MEDICAL_MODEL = "groq", "openai/gpt-oss-20b", ""
    from backend.main import app

    frontend = REPO / "frontend" / "dist"
    if not (frontend / "index.html").is_file():
        raise SystemExit("Build the production frontend before running the browser journeys.")
    static = Starlette(routes=[Mount("/", app=StaticFiles(directory=frontend, html=True))])

    async def combined(scope, receive, send):
        target = static if scope["type"] == "http" and not scope["path"].startswith("/api/") else app
        await target(scope, receive, send)

    uvicorn.run(combined, host="127.0.0.1", port=PORTS[mode], access_log=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=PORTS)
    main(parser.parse_args().mode)
