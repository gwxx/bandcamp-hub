from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from app.config import APP_VERSION, STATIC_DIR, TEMPLATES_DIR
from app.database import init_db
from app.routers.api import router as api_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Bandcamp-Hub", version=APP_VERSION, lifespan=lifespan)

STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

templates = Jinja2Templates(directory=TEMPLATES_DIR)

app.include_router(api_router)

@app.get("/")
def index(request: Request):
    return templates.TemplateResponse(request, "index.html", {"app_version": APP_VERSION})
