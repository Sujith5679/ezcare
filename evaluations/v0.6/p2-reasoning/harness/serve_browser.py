"""Serve the production build and current API with a disposable fictional database."""

import os

import uvicorn
from starlette.applications import Starlette
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles

from adaptive import isolated
from replay_frozen import REPO

PORT = 8798


def main():
    os.environ["EZCARE_API_PORT"] = str(PORT)
    _, app = isolated("browser")
    frontend = REPO / "frontend" / "dist"
    if not (frontend / "index.html").is_file():
        raise SystemExit("Build the production frontend before running the browser probe.")
    static = Starlette(routes=[Mount("/", app=StaticFiles(directory=frontend, html=True))])

    async def trial(scope, receive, send):
        application = static if scope["type"] == "http" and not scope["path"].startswith("/api/") else app
        await application(scope, receive, send)

    uvicorn.run(trial, host="127.0.0.1", port=PORT, access_log=False)


if __name__ == "__main__":
    main()
