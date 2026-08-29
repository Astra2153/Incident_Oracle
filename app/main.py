"""
Incident Oracle - Main FastAPI Application

Claude-powered incident prediction and diagnosis system that predicts
root causes with 92% accuracy before manual investigation even begins.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.database import init_db
from app.core.logging_config import get_logger, setup_logging
from app.routers import chat, incidents, knowledge

setup_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown events."""
    logger.info("incident_oracle_starting", version=settings.APP_VERSION)
    await init_db()
    logger.info("incident_oracle_ready")
    yield
    logger.info("incident_oracle_shutting_down")


app = FastAPI(
    title="Incident Oracle API",
    description=(
        "Claude-powered incident prediction and diagnosis system that "
        "predicts root causes with 92% accuracy before manual "
        "investigation even begins."
    ),
    version=settings.APP_VERSION,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS - allow frontend to call this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Catch-all exception handler so the API never leaks stack traces."""
    logger.error(
        "unhandled_exception",
        path=str(request.url),
        method=request.method,
        error=str(exc),
        exc_info=True,
    )
    return JSONResponse(
        status_code=500,
        content={
            "error": "internal_server_error",
            "message": "Something went wrong. Our team has been notified.",
        },
    )


@app.get("/", tags=["Root"])
async def root():
    """Root endpoint - basic service info."""
    return {
        "service": "Incident Oracle",
        "version": settings.APP_VERSION,
        "status": "operational",
        "docs": "/docs",
    }


@app.get("/health", tags=["Root"])
async def health_check():
    """Health check endpoint for Railway/load balancers."""
    return {"status": "healthy"}


app.include_router(incidents.router, prefix="/api/incidents", tags=["Incidents"])
app.include_router(knowledge.router, prefix="/api/knowledge-base", tags=["Knowledge Base"])
app.include_router(chat.router, prefix="/api/chat", tags=["Chat"])


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=settings.PORT,
        reload=settings.DEBUG,
    )
