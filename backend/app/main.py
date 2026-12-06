"""ClaimFlow application entry point."""

from fastapi import FastAPI, HTTPException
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


@app.get("/")
def root():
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
