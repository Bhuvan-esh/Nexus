from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.api.v1.api_router import api_router
from app.db.cache import cache
from app.db.database import db
from app.adaptive_learning.quarantine_producer import quarantine_producer

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Initialize db, caches and quarantine streaming
    print(f"Starting {settings.PROJECT_NAME} in [{settings.ENVIRONMENT}] mode...")
    await db.initialize()
    await cache.initialize()
    await quarantine_producer.initialize()
    yield
    # Shutdown: Clean up connections
    print(f"Shutting down {settings.PROJECT_NAME}...")
    await quarantine_producer.close()
    await cache.close()
    await db.close()

app = FastAPI(
    title="Nexus Transliteration Engine",
    description="Next-generation Kannada transliteration, structural intelligence, and adaptive learning API",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
    lifespan=lifespan,
)

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_HOSTS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount API Routers (supporting both /api/v1 and legacy/frontend /api paths)
app.include_router(api_router, prefix=settings.API_V1_PREFIX)
app.include_router(api_router, prefix="/api")

# Top-level WebSocket route for frontend stream.js
from app.api.v1.endpoints.stream import websocket_frontend_streaming
app.add_api_websocket_route("/ws/transliterate", websocket_frontend_streaming)

@app.get("/", include_in_schema=False)
async def root():
    return {
        "service": settings.PROJECT_NAME,
        "docs": "/docs",
        "health": f"{settings.API_V1_PREFIX}/health"
    }
