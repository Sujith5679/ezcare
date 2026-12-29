import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import config
from .api import accounts, admin, care, chat, longitudinal, matching, reports, workspace
from .auth.demo import seed
from .providers.chat import NATIVE_TOOLS, configured, medical_model
from .services.discovery.contracts import PLACES, SPECIALTIES, Preferences
from .services.discovery.search import search
from .services.documents.limits import UPLOAD_BYTES
from .services.scheduler import run_due, schedule


@asynccontextmanager
async def lifespan(app):
    await asyncio.to_thread(seed)
    await asyncio.to_thread(run_due)
    stop = asyncio.Event()
    task = asyncio.create_task(schedule(stop))
    try:
        yield
    finally:
        stop.set()
        await task


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@app.middleware("http")
async def local_requests(request: Request, next_handler):
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        if (request.headers.get("sec-fetch-site") == "cross-site"
                or origin is not None and origin not in {config.UI_ORIGIN, config.API_ORIGIN}):
            return JSONResponse({"detail": "Use the local EzCare application."}, 403)
        try:
            length = int(request.headers.get("content-length", "0"))
        except ValueError:
            return JSONResponse({"detail": "Invalid request length."}, 400)
        limit = (UPLOAD_BYTES + 8192 if request.url.path in {"/api/reports", "/api/conversations/attachments",
                 "/api/conversations/report"} else 4 * 1024**2 + 8192)
        if request.headers.get("transfer-encoding") or not 0 <= length <= limit:
            return JSONResponse({"detail": "This request exceeds the local upload limit."}, 413)
    response = await next_handler(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.get("/api/status")
def status():
    return {"ready": True, "provider": config.PROVIDER, "model": config.MODEL,
            "provider_notice": configured(), "native_tools": NATIVE_TOOLS,
            "local_medical_model": medical_model() or None,
            "asset_bundle_present": (config.KNOWLEDGE / config.ASSET_MANIFEST).is_file()}


@app.get("/api/discovery/options")
def options():
    return {"places": [{"key": key, "title": place[0]} for key, place in PLACES.items()],
            "specialties": SPECIALTIES}


@app.post("/api/discovery")
async def discover(preferences: Preferences):
    accounts.rate_limit("discovery", 15, 60)
    if not preferences.coordinates():
        return JSONResponse({"detail": "Select a public city or enter valid coordinates."}, 422)
    return await search(preferences)


for router in (accounts.router, reports.router, chat.router, workspace.router, care.router, matching.router,
               admin.router, admin.credentials, longitudinal.router, longitudinal.monitoring):
    app.include_router(router, prefix="/api")
