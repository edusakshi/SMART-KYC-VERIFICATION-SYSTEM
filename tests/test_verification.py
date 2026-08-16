"""
Tests run against an in-memory SQLite DB via dependency override, so
`pytest` works in CI with no external Postgres running. Tesseract IS a
real dependency here (installed via apt in CI - see .github/workflows/ci.yml)
because these tests upload the real synthetic sample images from
sample_documents/ and check the actual OCR + validation pipeline output,
not a mocked one. GEMINI_API_KEY is not set in CI, so these tests also
double as a check that the "AI reviewer is down" fallback path works.
"""
import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database import Base, get_db

SAMPLES_DIR = os.path.join(os.path.dirname(__file__), "..", "sample_documents")

engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(autouse=True)
def setup_and_teardown_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


client = TestClient(app)


def signup_and_login(email="user@example.com", password="testpass123", role="user"):
    client.post("/auth/signup", json={"email": email, "password": password, "role": role})
    resp = client.post("/auth/login", data={"username": email, "password": password})
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def upload_sample(headers, filename, document_type, claimed_name):
    path = os.path.join(SAMPLES_DIR, filename)
    with open(path, "rb") as f:
        return client.post(
            "/verifications",
            headers=headers,
            data={"document_type": document_type, "claimed_name": claimed_name},
            files={"file": (filename, f, "image/png")},
        )


def test_health_check():
    resp = client.get("/health")
    assert resp.status_code == 200


def test_signup_and_login():
    headers = signup_and_login()
    assert "Authorization" in headers


def test_verification_requires_auth():
    path = os.path.join(SAMPLES_DIR, "sample_pan_valid.png")
    with open(path, "rb") as f:
        resp = client.post(
            "/verifications",
            data={"document_type": "pan", "claimed_name": "Rahul Sharma"},
            files={"file": ("sample_pan_valid.png", f, "image/png")},
        )
    assert resp.status_code == 401


def test_valid_pan_document_is_verified():
    headers = signup_and_login("panuser@example.com")
    resp = upload_sample(headers, "sample_pan_valid.png", "pan", "Rahul Sharma")
    assert resp.status_code == 201
    body = resp.json()
    assert body["extracted_id_number"] == "ABCDE1234F"
    assert body["name_match_score"] == 100
    assert body["verdict"] == "verified"
    assert body["flags"] == []


def test_name_mismatch_flags_for_review_or_rejection():
    headers = signup_and_login("mismatchuser@example.com")
    resp = upload_sample(headers, "sample_pan_name_mismatch.png", "pan", "Rohit Gupta")
    assert resp.status_code == 201
    body = resp.json()
    assert body["verdict"] in ["needs_review", "rejected"]
    assert len(body["flags"]) > 0


def test_bad_format_document_is_rejected():
    headers = signup_and_login("badformatuser@example.com")
    resp = upload_sample(headers, "sample_pan_bad_format.png", "pan", "Neha Singh")
    assert resp.status_code == 201
    body = resp.json()
    assert body["format_valid"] == "False"
    assert body["verdict"] == "rejected"


def test_user_cannot_view_others_verification():
    headers_a = signup_and_login("a@example.com")
    headers_b = signup_and_login("b@example.com")

    created = upload_sample(headers_a, "sample_pan_valid.png", "pan", "Rahul Sharma").json()

    resp = client.get(f"/verifications/{created['id']}", headers=headers_b)
    assert resp.status_code == 403


def test_admin_can_view_all_and_review():
    user_headers = signup_and_login("regularuser@example.com")
    admin_headers = signup_and_login("adminuser@example.com", role="admin")

    created = upload_sample(user_headers, "sample_pan_name_mismatch.png", "pan", "Rohit Gupta").json()

    # regular user cannot patch review status
    resp = client.patch(
        f"/verifications/{created['id']}/review", json={"verdict": "verified"}, headers=user_headers
    )
    assert resp.status_code == 403

    # admin can
    resp = client.patch(
        f"/verifications/{created['id']}/review", json={"verdict": "verified"}, headers=admin_headers
    )
    assert resp.status_code == 200
    assert resp.json()["verdict"] == "verified"
    assert resp.json()["reviewed_by_id"] is not None


def test_analytics_requires_admin():
    user_headers = signup_and_login("noadmin2@example.com")
    resp = client.get("/verifications/analytics/summary", headers=user_headers)
    assert resp.status_code == 403


def test_analytics_summary_counts():
    admin_headers = signup_and_login("adminanalytics@example.com", role="admin")
    upload_sample(admin_headers, "sample_pan_valid.png", "pan", "Rahul Sharma")
    upload_sample(admin_headers, "sample_pan_bad_format.png", "pan", "Neha Singh")

    resp = client.get("/verifications/analytics/summary", headers=admin_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_verifications"] >= 2
    assert "pan" in body["by_document_type"]
