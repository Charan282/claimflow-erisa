"""ClaimFlow application entry point."""

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.exceptions import RequestValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.errors import sanitized_validation_error_handler
from app.api.middleware import security_headers_middleware
from app.api.routes.authentication import router as authentication_router
from app.api.routes.imports import router as imports_router
from app.api.routes.claims import router as claims_router
from app.api.routes.dashboard import router as dashboard_router
from app.api.routes.ai import router as ai_router
from app.db.session import SessionLocal


app = FastAPI(
    title="ClaimFlow API",
    description="Healthcare Claims Recovery Management API",
    version="0.1.0",
)

app.add_exception_handler(
    RequestValidationError,
    sanitized_validation_error_handler,
)

app.middleware("http")(security_headers_middleware)

app.include_router(authentication_router)
app.include_router(imports_router)
app.include_router(claims_router)
app.include_router(dashboard_router)
app.include_router(ai_router)


SERVE_FRONTEND = (
    os.getenv("CLAIMFLOW_SERVE_FRONTEND", "false").lower()
    == "true"
)

FRONTEND_DIST = (
    Path(__file__).resolve().parents[2]
    / "frontend"
    / "dist"
)

if SERVE_FRONTEND:
    if not (FRONTEND_DIST / "index.html").is_file():
        raise RuntimeError("Compiled frontend is unavailable")

    app.mount(
        "/assets",
        StaticFiles(directory=FRONTEND_DIST / "assets"),
        name="frontend-assets",
    )

    @app.get("/favicon.svg", include_in_schema=False)
    def frontend_favicon():
        return FileResponse(FRONTEND_DIST / "favicon.svg")


@app.get("/")
def root():
    if SERVE_FRONTEND:
        return FileResponse(
            FRONTEND_DIST / "index.html",
            headers={"Cache-Control": "no-cache"},
        )

    return {
        "application": "ClaimFlow",
        "message": "Welcome to ClaimFlow API",
        "version": "0.1.0",
    }


@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "service": "claimflow-api",
    }


@app.get("/api/ready")
def readiness_check():
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))

    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        ) from None

    return {
        "status": "ready",
        "database": "available",
    }
