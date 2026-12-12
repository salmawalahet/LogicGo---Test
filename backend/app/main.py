
"""
HelmetGuard FastAPI application.
"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from backend.app.database import (
    connect_to_mongodb,
    close_mongodb_connection
)
from backend.app.routers import zones, inspections
from backend.app.services.detector import HelmetDetector


ROOT_DIR = Path(__file__).resolve().parents[2]
PERSON_MODEL_PATH = ROOT_DIR / "yolo11n.pt"
HELMET_MODEL_PATH = ROOT_DIR / "models" / "helmet_detection.pt"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize and close application resources."""

    print("Starting HelmetGuard API...")

    client, db = connect_to_mongodb()

    app.state.mongo_client = client
    app.state.db = db

    print("HelmetGuard database initialized.")

    try:
        # Load person detection model once.
        detector = HelmetDetector(
            model_path=str(PERSON_MODEL_PATH)
        )

        # Load dedicated helmet detection model once.
        detector.load_helmet_model(
            str(HELMET_MODEL_PATH)
        )

        app.state.detector = detector

        print("HelmetGuard detector initialized.")

        yield

    finally:
        close_mongodb_connection(client)


app = FastAPI(
    title="HelmetGuard API",
    description="Two-Stage PPE Helmet Compliance Monitoring System",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc"
)


@app.get("/health", tags=["Health"])
async def health():
    """Check API, MongoDB and detector connectivity."""

    try:
        app.state.db.command("ping")

        detector = getattr(app.state, "detector", None)

        return {
            "success": True,
            "api_status": "running",
            "database_status": "connected",
            "person_model_status": (
                "loaded" if detector is not None else "not_loaded"
            ),
            "helmet_model_status": (
                "loaded"
                if detector is not None and detector.helmet_model is not None
                else "not_loaded"
            ),
            "database": "helmetguard"
        }

    except Exception as error:
        return {
            "success": False,
            "api_status": "running",
            "database_status": "disconnected",
            "error": str(error)
        }


app.include_router(zones.router, prefix="/api/v1")
app.include_router(inspections.router, prefix="/api/v1")


@app.get("/api/v1", tags=["General"])
async def api_information():
    """Return API information."""

    return {
        "application": "HelmetGuard",
        "version": "1.0.0",
        "documentation": "/docs",
        "health": "/health"
    }


STATIC_DIR = Path(__file__).resolve().parents[1] / "static"

if not STATIC_DIR.exists():
    raise RuntimeError(
        f"Static directory not found: {STATIC_DIR}"
    )

# Static files must be mounted last.
app.mount(
    "/",
    StaticFiles(directory=STATIC_DIR, html=True),
    name="static"
)
