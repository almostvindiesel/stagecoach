import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.routers.analyze import router as analyze_router
from backend.routers.auth import router as auth_router
from backend.routers.playlist import router as playlist_router
from backend.routers.scrape import router as scrape_router
from backend.session import get_redis

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        r = get_redis()
        await r.ping()
        logger.info("Redis connection OK")
    except Exception as e:
        logger.error(f"Redis connection failed: {e}")
    logger.info("Stage Coach API ready")
    yield


app = FastAPI(title="Stage Coach", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://localhost:8000", "https://127.0.0.1:8000", "http://localhost:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(scrape_router)
app.include_router(auth_router)
app.include_router(analyze_router)
app.include_router(playlist_router)


# Mount frontend last so API routes take precedence
app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")
