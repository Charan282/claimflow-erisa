
from fastapi import FastAPI



from fastapi.exceptions import RequestValidationError

from app.api.errors import (
    sanitized_validation_error_handler,
)

from app.api.routes.authentication import (
    router as authentication_router,
)


from app.api.middleware import security_headers_middleware

app = FastAPI(
    title="ClaimFlow API",
    description="Healthcare Claims Recovery Management API",
    version="0.1.0",
)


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



app.add_exception_handler(
    RequestValidationError,
    sanitized_validation_error_handler,
)

app.include_router(authentication_router)


app.middleware("http")(security_headers_middleware)


from app.api.routes.imports import router as imports_router

app.include_router(imports_router)


from app.api.routes.claims import router as claims_router

app.include_router(claims_router)


# Recovery analytics
from app.api.routes.dashboard import router as dashboard_router

app.include_router(dashboard_router)


# Advisory AI
from app.api.routes.ai import router as ai_router

app.include_router(ai_router)
