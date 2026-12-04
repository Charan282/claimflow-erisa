
from fastapi import FastAPI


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
