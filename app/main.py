import logging

from fastapi import FastAPI

from app.database import Base, engine
from app.routers import auth as auth_router
from app.routers import verification as verification_router

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Smart KYC Verification API",
    description="Uploads an identity document image, runs OCR + rule-based format/name "
                 "checks + a Gemini-powered consistency review, and returns a structured "
                 "verified / needs_review / rejected verdict with an auditable reason trail.",
    version="1.0.0",
)

app.include_router(auth_router.router)
app.include_router(verification_router.router)


@app.on_event("startup")
def create_tables_on_startup():
    try:
        Base.metadata.create_all(bind=engine)
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"Could not create tables on startup: {exc}")


@app.get("/health", tags=["health"])
def health_check():
    return {"status": "ok"}
