"""
FastAPI application: auth, chat, admin.
"""
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

# Load .env so OPENAI_API_KEY etc. are available to LangChain/agent
load_dotenv()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.database import Base, _engine, AsyncSessionLocal
from api.routers import auth, chat, history
from api.routers.admin import cache as admin_cache, users as admin_users


async def init_db():
    """Create tables if they don't exist."""
    Path("data").mkdir(exist_ok=True)
    async with _engine.begin() as conn:
        await conn.run_sync(lambda sync_conn: Base.metadata.create_all(sync_conn))


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield
    await _engine.dispose()


app = FastAPI(
    title="Semantic Cache RAG API",
    description="Chat interface with L1/L2 semantic cache, auth, and admin panel",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS for frontend_static (Next.js dev server on port 3000)
origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]
if os.environ.get("CORS_ORIGINS"):
    origins.extend(os.environ["CORS_ORIGINS"].split(","))

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(history.router, prefix="/api")
app.include_router(admin_cache.router, prefix="/api")
app.include_router(admin_users.router, prefix="/api")

# A2A Protocol: routes at /a2a (agent card at /a2a/.well-known/agent-card.json)
try:
    from api.a2a_app import setup_a2a_routes
    setup_a2a_routes(app)
except ImportError:
    # a2a-sdk not installed; A2A disabled
    pass


@app.get("/health")
async def health():
    """Liveness probe: service is running."""
    return {"status": "ok"}


@app.get("/ready")
async def ready():
    """
    Readiness probe: service can accept traffic.
    Checks cache backend (Qdrant/FAISS) connectivity.
    """
    import asyncio

    def _check_cache() -> tuple[bool, str]:
        try:
            import os

            from semantic_cache.config import load_config

            config = load_config()
            # Use same backend resolution as cache_factory (env overrides config)
            backend = (
                os.environ.get("CACHE_BACKEND")
                or os.environ.get("SEMANTIC_CACHE_BACKEND")
            )
            if backend is None:
                backend = getattr(config, "backend", "qdrant") or "qdrant"
            if backend == "qdrant":
                from qdrant_client import QdrantClient

                client = QdrantClient(
                    host=config.qdrant_host,
                    port=config.qdrant_port,
                )
                client.get_collections()
                return True, "qdrant"
            if backend == "redis":
                import redis

                url = getattr(config, "redis_url", "redis://localhost:6379")
                r = redis.from_url(url)
                r.ping()
                return True, "redis"
            return True, backend  # FAISS has no external deps
        except Exception as e:
            return False, str(e)

    loop = asyncio.get_event_loop()
    ok, detail = await loop.run_in_executor(None, _check_cache)
    if ok:
        return {"status": "ready", "cache_backend": detail}
    from fastapi.responses import JSONResponse

    return JSONResponse(
        status_code=503,
        content={"status": "not_ready", "error": detail},
    )
