import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.db.database import init_db
from app.core.config import get_settings
from app.services.search_service import AzureSearchService
from app.api import ingest, candidates, agent_tools

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifespan event handler for startup and shutdown.
    """
    # Startup
    logger.info("Starting up Internal Staffing Assistant API...")
    
    # Initialize database (create tables)
    logger.info("Initializing database...")
    await init_db()
    logger.info("Database initialized successfully")
    
    settings = get_settings()
    if settings.azure_search_endpoint and settings.azure_search_api_key:
        logger.info("Setting up Azure AI Search index...")
        try:
            search_service = AzureSearchService()
            search_service.create_index_if_not_exists()
            logger.info("Azure AI Search index ready")
        except Exception as e:
            logger.warning(f"Azure AI Search setup skipped: {e}")
    else:
        logger.info("Azure AI Search not configured - skipping (Phase 2 feature)")
    
    logger.info("Startup complete!")
    
    yield
    
    # Shutdown
    logger.info("Shutting down...")


# Create FastAPI application
app = FastAPI(
    title="Internal Staffing Assistant API",
    description="AI-powered candidate matching system for internal staffing decisions",
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(ingest.router)
app.include_router(candidates.router)
app.include_router(agent_tools.router)


@app.get("/health", tags=["Health"])
async def health_check():
    """
    Health check endpoint to verify API is running.
    """
    return {
        "status": "healthy",
        "service": "Internal Staffing Assistant API",
        "version": "1.0.0"
    }


@app.get("/", tags=["Root"])
async def root():
    """
    Root endpoint with API information.
    """
    return {
        "message": "Welcome to Internal Staffing Assistant API",
        "docs": "/docs",
        "health": "/health",
        "endpoints": {
            "ingest": "/api/ingest",
            "search": "/api/search",
            "candidates": "/api/candidates",
            "compare": "/api/candidates/compare",
            "shortlist": "/api/shortlist"
        }
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
