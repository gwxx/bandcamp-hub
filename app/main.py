import re
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from app.config import APP_TITLE, APP_VERSION, STATIC_DIR, TEMPLATES_DIR
from app.database import init_db
from app.routers.api import router as api_router

_PHONE_UA_RE = re.compile(r"(iPhone|iPod|Windows Phone|Mobile)", re.IGNORECASE)


def _is_phone_user_agent(user_agent: str) -> bool:
    ua = user_agent or ""
    if "ipad" in ua.lower():
        return False
    return bool(_PHONE_UA_RE.search(ua))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title=APP_TITLE, version=APP_VERSION, lifespan=lifespan)

STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

templates = Jinja2Templates(directory=TEMPLATES_DIR)

app.include_router(api_router)

@app.get("/")
def index(request: Request, desktop: str = ""):
    if desktop != "1" and _is_phone_user_agent(request.headers.get("user-agent", "")):
        return RedirectResponse(url="/m", status_code=302, headers={"Vary": "User-Agent"})
    resp = templates.TemplateResponse(request, "index.html", {"app_version": APP_VERSION})
    resp.headers["Vary"] = "User-Agent"
    return resp


@app.get("/m")
def mobile_companion(request: Request):
    return templates.TemplateResponse(request, "mobile.html", {"app_version": APP_VERSION})


@app.get("/m/manifest.webmanifest")
def mobile_manifest():
    return FileResponse(
        STATIC_DIR / "mobile-manifest.webmanifest",
        media_type="application/manifest+json",
    )


@app.get("/m/sw.js")
def mobile_service_worker():
    return FileResponse(
        STATIC_DIR / "mobile-sw.js",
        media_type="application/javascript",
        headers={
            "Service-Worker-Allowed": "/m",
            "Cache-Control": "no-cache",
        },
    )
